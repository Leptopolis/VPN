package org.example.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.net.VpnService;
import android.os.Build;
import android.os.ParcelFileDescriptor;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class VlessVpnService extends VpnService {
    private static final String TAG = "VlessVpnService";
    private static final String CHANNEL_ID = "vless_vpn";
    private static final int NOTIFICATION_ID = 1001;

    private ParcelFileDescriptor vpnInterface;
    private Process xrayProcess;
    private Process tun2socksProcess;

    private void fileLog(String msg) {
        Log.d(TAG, msg);
        try {
            File f = new File(getFilesDir(), "vpn_service.log");
            String ts = new SimpleDateFormat("HH:mm:ss.SSS", Locale.US).format(new Date());
            try (FileOutputStream fos = new FileOutputStream(f, true)) {
                fos.write((ts + " " + msg + "\n").getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) {}
    }

    public static void start(Context context, String configPath, String xrayPath,
                             String tun2socksPath, int socksPort) {
        Intent intent = new Intent(context, VlessVpnService.class);
        intent.setAction("START");
        intent.putExtra("config_path", configPath);
        intent.putExtra("xray_path", xrayPath);
        intent.putExtra("tun2socks_path", tun2socksPath);
        intent.putExtra("socks_port", socksPort);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    public static void stop(Context context) {
        Intent intent = new Intent(context, VlessVpnService.class);
        intent.setAction("STOP");
        context.startService(intent);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && "STOP".equals(intent.getAction())) {
            fileLog("STOP requested");
            stopVpn();
            stopForeground(true);
            stopSelf();
            return START_NOT_STICKY;
        }

        String configPath = intent != null ? intent.getStringExtra("config_path") : null;
        String xrayPath = intent != null ? intent.getStringExtra("xray_path") : null;
        String tun2socksPath = intent != null ? intent.getStringExtra("tun2socks_path") : null;
        int socksPort = intent != null ? intent.getIntExtra("socks_port", 10808) : 10808;

        fileLog("START requested");
        startForegroundNotification();
        startVpn(configPath, xrayPath, tun2socksPath, socksPort);
        return START_STICKY;
    }

    private void startForegroundNotification() {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID, "VLESS VPN", NotificationManager.IMPORTANCE_LOW);
            nm.createNotificationChannel(ch);
        }
        Notification.Builder builder = (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);

        builder.setContentTitle("VLESS Reality VPN")
                .setContentText("VPN подключён")
                .setSmallIcon(android.R.drawable.ic_lock_lock);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIFICATION_ID, builder.build(),
                    android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(NOTIFICATION_ID, builder.build());
        }
    }

    private void startVpn(String configPath, String xrayPath, String tun2socksPath, int socksPort) {
        try {
            fileLog("xrayPath=" + xrayPath + " tun2socksPath=" + tun2socksPath + " config=" + configPath);

            Builder builder = new Builder();
            builder.setSession("VLESS Reality VPN");
            builder.addAddress("10.0.0.2", 32);
            builder.addRoute("0.0.0.0", 0);
            builder.addDnsServer("1.1.1.1");
            builder.addDnsServer("8.8.8.8");
            builder.setMtu(1400);
            vpnInterface = builder.establish();

            if (vpnInterface == null) {
                fileLog("establish() returned null");
                return;
            }
            fileLog("TUN established fd=" + vpnInterface.getFd());

            ProcessBuilder xpb = new ProcessBuilder(xrayPath, "run", "-c", configPath);
            xpb.redirectErrorStream(true);
            xrayProcess = xpb.start();
            drainStream("xray", xrayProcess.getInputStream());

            if (!waitForPort("127.0.0.1", socksPort, 5000)) {
                fileLog("Xray SOCKS port did not open");
                stopVpn();
                return;
            }
            fileLog("Xray SOCKS port open on " + socksPort);

            int fd = vpnInterface.getFd();
            try {
                Os.fcntlInt(vpnInterface.getFileDescriptor(), OsConstants.F_SETFD, 0);
            } catch (Exception e) {
                fileLog("fcntlInt failed: " + e);
            }

            ProcessBuilder tpb = new ProcessBuilder(
                    tun2socksPath,
                    "-device", "fd://" + fd,
                    "-proxy", "socks5://127.0.0.1:" + socksPort,
                    "-loglevel", "info"
            );
            tpb.redirectErrorStream(true);
            tun2socksProcess = tpb.start();
            drainStream("tun2socks", tun2socksProcess.getInputStream());

            Thread.sleep(500);
            if (tun2socksProcess != null && !tun2socksProcess.isAlive()) {
                fileLog("tun2socks exited early with code " + tun2socksProcess.exitValue());
            } else {
                fileLog("tun2socks running");
            }

        } catch (Exception e) {
            fileLog("startVpn failed: " + e);
            stopVpn();
        }
    }

    private boolean waitForPort(String host, int port, int timeoutMs) {
        long end = System.currentTimeMillis() + timeoutMs;
        while (System.currentTimeMillis() < end) {
            try (Socket s = new Socket()) {
                s.connect(new InetSocketAddress(host, port), 200);
                return true;
            } catch (Exception ignored) {
                try { Thread.sleep(100); } catch (InterruptedException e) { return false; }
            }
        }
        return false;
    }

    private void drainStream(final String prefix, final InputStream is) {
        Thread t = new Thread(() -> {
            try {
                byte[] buf = new byte[1024];
                int n;
                while ((n = is.read(buf)) > 0) {
                    fileLog(prefix + ": " + new String(buf, 0, n).trim());
                }
            } catch (Exception ignored) {}
        });
        t.setDaemon(true);
        t.start();
    }

    private void stopVpn() {
        fileLog("stopVpn()");
        try { if (tun2socksProcess != null) tun2socksProcess.destroy(); } catch (Exception ignored) {}
        try { if (xrayProcess != null) xrayProcess.destroy(); } catch (Exception ignored) {}
        try { if (vpnInterface != null) vpnInterface.close(); } catch (Exception ignored) {}
        tun2socksProcess = null;
        xrayProcess = null;
        vpnInterface = null;
    }

    @Override
    public void onDestroy() {
        fileLog("onDestroy()");
        stopVpn();
        stopForeground(true);
        super.onDestroy();
    }
}
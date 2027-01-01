package org.example.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.VpnService;
import android.os.Build;
import android.os.ParcelFileDescriptor;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;

import java.io.File;
import java.io.InputStream;
import java.net.InetSocketAddress;
import java.net.Socket;

public class VlessVpnService extends VpnService {
    private static final String TAG = "VlessVpnService";
    private static final String CHANNEL_ID = "vless_vpn";
    private static final int NOTIFICATION_ID = 1001;

    private ParcelFileDescriptor vpnInterface;
    private Process xrayProcess;
    private Process tun2socksProcess;
    private Thread logThread;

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
            stopVpn();
            stopSelf();
            return START_NOT_STICKY;
        }

        String configPath = intent != null ? intent.getStringExtra("config_path") : null;
        String xrayPath = intent != null ? intent.getStringExtra("xray_path") : null;
        String tun2socksPath = intent != null ? intent.getStringExtra("tun2socks_path") : null;
        int socksPort = intent != null ? intent.getIntExtra("socks_port", 10808) : 10808;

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
            Builder builder = new Builder();
            builder.setSession("VLESS Reality VPN");
            builder.addAddress("10.0.0.2", 32);
            builder.addRoute("0.0.0.0", 0);
            builder.addDnsServer("1.1.1.1");
            builder.addDnsServer("8.8.8.8");
            builder.setMtu(1400);
            vpnInterface = builder.establish();

            if (vpnInterface == null) {
                Log.e(TAG, "establish() returned null");
                return;
            }

            // 1. Запуск Xray (proxy-режим: socks 127.0.0.1:10808)
            ProcessBuilder xpb = new ProcessBuilder(xrayPath, "run", "-c", configPath);
            xpb.redirectErrorStream(true);
            xrayProcess = xpb.start();
            drainStream(xrayProcess.getInputStream());

            // Ждём, пока Xray откроет SOCKS-порт
            if (!waitForPort("127.0.0.1", socksPort, 5000)) {
                Log.e(TAG, "Xray SOCKS port did not open");
                stopVpn();
                return;
            }

            // 2. Передаём FD в tun2socks
            int fd = vpnInterface.getFd();
            // Убираем FD_CLOEXEC, чтобы дочерний процесс унаследовал дескриптор
            Os.fcntlInt(fd, OsConstants.F_SETFD, 0);

            ProcessBuilder tpb = new ProcessBuilder(
                    tun2socksPath,
                    "-device", "fd://" + fd,
                    "-proxy", "socks5://127.0.0.1:" + socksPort,
                    "-loglevel", "info"
            );
            tpb.redirectErrorStream(true);
            tun2socksProcess = tpb.start();
            drainStream(tun2socksProcess.getInputStream());

        } catch (Exception e) {
            Log.e(TAG, "startVpn failed", e);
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

    private void drainStream(final InputStream is) {
        logThread = new Thread(() -> {
            try {
                byte[] buf = new byte[1024];
                int n;
                while ((n = is.read(buf)) > 0) {
                    Log.d(TAG, new String(buf, 0, n));
                }
            } catch (Exception ignored) {}
        });
        logThread.setDaemon(true);
        logThread.start();
    }

    private void stopVpn() {
        try { if (tun2socksProcess != null) tun2socksProcess.destroy(); } catch (Exception ignored) {}
        try { if (xrayProcess != null) xrayProcess.destroy(); } catch (Exception ignored) {}
        try { if (vpnInterface != null) vpnInterface.close(); } catch (Exception ignored) {}
        tun2socksProcess = null;
        xrayProcess = null;
        vpnInterface = null;
    }

    @Override
    public void onDestroy() {
        stopVpn();
        stopForeground(true);
        super.onDestroy();
    }
}
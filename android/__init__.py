self._last_service_log = ""
Clock.schedule_interval(self._poll_service_log, 1.0)
from db import save_recovery_metrics


class RecoveryTracker:
    def __init__(self, experiment_id, baseline_ready_pods=None, tolerance=0.95, stable_intervals=2):
        self.experiment_id = experiment_id

        # ✅ FIXED
        self.baseline_ready_pods = baseline_ready_pods

        self.tolerance = tolerance
        self.stable_intervals_required = stable_intervals

        self.reset()

    # ---------------------------------------
    def reset(self):
        self.anomaly_start = None
        self.recovery_start = None
        self.recovery_end = None

        self.min_ready_pods = float("inf")
        self.stable_intervals = 0
        self.active = False
        self.last_restart_count = None

    # ---------------------------------------
    def start_anomaly(self, timestamp, ready_pods, restart_count):
        if self.active:
            return

        self.anomaly_start = timestamp
        self.last_restart_count = restart_count
        self.min_ready_pods = ready_pods
        self.active = True

        print("🩺 Recovery Event: anomaly_started")

    # ---------------------------------------
    def observe(self, timestamp, ready_pods, restart_count):
        if not self.active:
            return None

        # Track minimum availability
        self.min_ready_pods = min(self.min_ready_pods, ready_pods)

        # Restart stability
        restarts_delta = restart_count - self.last_restart_count
        self.last_restart_count = restart_count

        # ✅ FIXED baseline usage
        if self.baseline_ready_pods and self.baseline_ready_pods > 0:
            threshold = self.baseline_ready_pods * self.tolerance
        else:
            threshold = 0

        is_stable = (
            restarts_delta == 0 and
            ready_pods >= threshold
        )

        if is_stable:
            self.stable_intervals += 1
        else:
            self.stable_intervals = 0

        # Recovery started
        if self.recovery_start is None and self.stable_intervals == 1:
            self.recovery_start = timestamp
            print("🩺 Recovery Event: recovery_started")

        # Recovery completed
        if self.stable_intervals >= self.stable_intervals_required:
            self.recovery_end = timestamp
            print("🩺 Recovery Event: recovery_completed")

            result = self.finish()
            self.reset()
            return result

        return None

    # ---------------------------------------
    def finish(self):

        # ✅ MTTR calculation
        mttr = int((self.recovery_end - self.anomaly_start).total_seconds())

        # ✅ FIXED baseline usage + safe division
        if self.baseline_ready_pods and self.baseline_ready_pods > 0:
            drop = (
                (self.baseline_ready_pods - self.min_ready_pods)
                / self.baseline_ready_pods
            ) * 100
            availability_drop = max(0, drop)
        else:
            availability_drop = 0

        availability_drop = round(availability_drop, 2)

        result = {
            "experiment_id": self.experiment_id,
            "mttr_seconds": mttr,
            "availability_drop": availability_drop,
            "full_recovery_time": mttr,
            "recovery_success": True
        }

        # --------------------------------
        # SAVE TO DB
        # --------------------------------
        save_recovery_metrics(result)
        print(f"✅ Recovery metrics stored (MTTR={mttr}s)")

        return result

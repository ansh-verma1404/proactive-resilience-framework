import subprocess
import time
import os


COOLDOWN_SECONDS = 60
MAX_REPLICAS = 5
KUBE_CONTEXT = os.environ.get("KUBECTL_CONTEXT", "kind-resilience-platform")

last_execution_by_experiment = {}


def can_execute(experiment_id=None):
    cooldown_key = experiment_id or "global"
    previous_execution = last_execution_by_experiment.get(cooldown_key, 0)
    current_time = time.time()

    if current_time - previous_execution < COOLDOWN_SECONDS:
        print(f"[experiment {cooldown_key}] Cooldown active, skipping fix")
        return False

    last_execution_by_experiment[cooldown_key] = current_time
    return True


def run_command(cmd):
    print("Executing:", cmd)

    try:
        subprocess.run(cmd, shell=True, check=True)
        print("Command executed")
        return True
    except Exception as e:
        print("Execution failed:", e)
        return False


def get_current_replicas(deployment="cartservice", namespace="default"):
    try:
        result = subprocess.check_output(
            (
                f"kubectl --context {KUBE_CONTEXT} get deployment {deployment} -n {namespace} "
                "-o=jsonpath='{.spec.replicas}'"
            ),
            shell=True,
        )
        return int(result.decode().strip().replace("'", ""))
    except Exception:
        return 1


def safe_scale_up(deployment="cartservice", namespace="default"):
    replicas = get_current_replicas(deployment=deployment, namespace=namespace)

    if replicas < MAX_REPLICAS:
        new_replicas = replicas + 1
        print(f"Scaling up: {replicas} -> {new_replicas}")
        success = run_command(
            f"kubectl --context {KUBE_CONTEXT} scale deployment {deployment} -n {namespace} --replicas={new_replicas}"
        )
        return success, "scaled_up"

    print("Max replicas reached, skipping scaling")
    return False, "max_replicas_reached"


def execute_named_fix(
    recommended_fix,
    experiment_id=None,
    deployment="cartservice",
    namespace="default",
):
    prefix = f"[experiment {experiment_id}] " if experiment_id else ""

    if recommended_fix == "increase_memory_limit":
        print(f"{prefix}Fix: memory issue -> restart deployment")
        success = run_command(
            f"kubectl --context {KUBE_CONTEXT} rollout restart deployment {deployment} -n {namespace}"
        )
        return {"attempted": True, "executed": success, "reason": "restart_deployment"}

    if recommended_fix == "increase_cpu_limit":
        print(f"{prefix}Fix: cpu issue -> scaling (safe)")
        success, reason = safe_scale_up(deployment=deployment, namespace=namespace)
        return {"attempted": True, "executed": success, "reason": reason}

    if recommended_fix in {"restart_deployment", "restart_service"}:
        print(f"{prefix}Fix: restart deployment")
        success = run_command(
            f"kubectl --context {KUBE_CONTEXT} rollout restart deployment {deployment} -n {namespace}"
        )
        return {"attempted": True, "executed": success, "reason": "restart_deployment"}

    if recommended_fix == "check_network":
        print(f"{prefix}Fix: network issue -> scaling (safe)")
        success, reason = safe_scale_up(deployment=deployment, namespace=namespace)
        return {"attempted": True, "executed": success, "reason": reason}

    print(f"{prefix}No executable fix mapped for {recommended_fix}")
    return {"attempted": False, "executed": False, "reason": "no_fix_mapping"}


def execute_fix(
    recommended_fix,
    experiment_id=None,
    deployment="cartservice",
    namespace="default",
):
    if not recommended_fix or recommended_fix == "investigate_manually":
        print("No automated fix selected, skipping execution")
        return {
            "attempted": False,
            "executed": False,
            "reason": "manual_investigation_required",
        }

    if not can_execute(experiment_id=experiment_id):
        return {"attempted": True, "executed": False, "reason": "cooldown_active"}

    return execute_named_fix(
        recommended_fix,
        experiment_id=experiment_id,
        deployment=deployment,
        namespace=namespace,
    )


if __name__ == "__main__":
    print("Pass a recommended fix from brain.py; standalone DB fallback is disabled.")

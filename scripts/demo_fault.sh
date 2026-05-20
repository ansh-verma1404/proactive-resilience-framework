#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: ./demo_fault.sh <service> <restart|outage|replica-drop> [seconds]"
  echo "Example: ./demo_fault.sh api-gateway outage 20"
  exit 1
fi

SERVICE="$1"
FAULT="$2"
DURATION="${3:-20}"
NAMESPACE="default"
KUBE_CONTEXT="${KUBECTL_CONTEXT:-kind-resilience-platform}"

case "$FAULT" in
  restart)
    echo "Injecting restart fault into ${SERVICE}"
    kubectl --context "${KUBE_CONTEXT}" rollout restart deployment "${SERVICE}" -n "${NAMESPACE}"
    kubectl --context "${KUBE_CONTEXT}" rollout status deployment "${SERVICE}" -n "${NAMESPACE}" --timeout=120s
    ;;
  outage)
    echo "Injecting full outage fault into ${SERVICE} for ${DURATION}s"
    ORIGINAL_REPLICAS="$(kubectl --context "${KUBE_CONTEXT}" get deployment "${SERVICE}" -n "${NAMESPACE}" -o=jsonpath='{.spec.replicas}')"
    kubectl --context "${KUBE_CONTEXT}" scale deployment "${SERVICE}" -n "${NAMESPACE}" --replicas=0
    sleep "${DURATION}"
    kubectl --context "${KUBE_CONTEXT}" scale deployment "${SERVICE}" -n "${NAMESPACE}" --replicas="${ORIGINAL_REPLICAS}"
    kubectl --context "${KUBE_CONTEXT}" rollout status deployment "${SERVICE}" -n "${NAMESPACE}" --timeout=120s
    ;;
  replica-drop)
    echo "Injecting partial replica drop into ${SERVICE} for ${DURATION}s"
    ORIGINAL_REPLICAS="$(kubectl --context "${KUBE_CONTEXT}" get deployment "${SERVICE}" -n "${NAMESPACE}" -o=jsonpath='{.spec.replicas}')"
    if [ "${ORIGINAL_REPLICAS}" -le 1 ]; then
      echo "Service has only ${ORIGINAL_REPLICAS} replica. Use 'outage' or scale it up first."
      exit 1
    fi
    TARGET_REPLICAS=$((ORIGINAL_REPLICAS - 1))
    kubectl --context "${KUBE_CONTEXT}" scale deployment "${SERVICE}" -n "${NAMESPACE}" --replicas="${TARGET_REPLICAS}"
    sleep "${DURATION}"
    kubectl --context "${KUBE_CONTEXT}" scale deployment "${SERVICE}" -n "${NAMESPACE}" --replicas="${ORIGINAL_REPLICAS}"
    kubectl --context "${KUBE_CONTEXT}" rollout status deployment "${SERVICE}" -n "${NAMESPACE}" --timeout=120s
    ;;
  *)
    echo "Unknown fault type: ${FAULT}"
    echo "Use one of: restart, outage, replica-drop"
    exit 1
    ;;
esac

echo "Fault flow completed for ${SERVICE}"

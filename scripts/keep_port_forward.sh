#!/bin/zsh

set -u

if [ "$#" -lt 4 ]; then
  echo "Usage: ./keep_port_forward.sh <namespace> <resource> <local_port> <remote_port>"
  echo "Example: ./keep_port_forward.sh default svc/checkoutservice 8081 80"
  exit 1
fi

NAMESPACE="$1"
RESOURCE="$2"
LOCAL_PORT="$3"
REMOTE_PORT="$4"
KUBE_CONTEXT="${KUBECTL_CONTEXT:-kind-resilience-platform}"

echo "Keeping port-forward alive for ${RESOURCE} in namespace ${NAMESPACE} on ${LOCAL_PORT}:${REMOTE_PORT} using context ${KUBE_CONTEXT}"

while true; do
  echo "Starting port-forward: kubectl --context ${KUBE_CONTEXT} port-forward ${RESOURCE} ${LOCAL_PORT}:${REMOTE_PORT} -n ${NAMESPACE}"
  kubectl --context "${KUBE_CONTEXT}" port-forward "${RESOURCE}" "${LOCAL_PORT}:${REMOTE_PORT}" -n "${NAMESPACE}"
  echo "Port-forward disconnected. Retrying in 2 seconds..."
  sleep 2
done

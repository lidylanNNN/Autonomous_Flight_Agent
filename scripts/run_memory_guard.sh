#!/usr/bin/env bash
set -euo pipefail

# 所有演示入口及子进程共享同一内存预算；进入后不重复创建 scope。
if [[ $# -eq 0 ]]; then
  echo "Usage: $0 <command> [arguments...]" >&2
  exit 2
fi
if grep -q '/flightdemo.slice/' /proc/self/cgroup; then
  exec "$@"
fi
systemctl --user set-property --runtime flightdemo.slice \
  MemoryHigh=2560M MemoryMax=3G MemorySwapMax=256M
for pair in MemoryHigh:2684354560 MemoryMax:3221225472 MemorySwapMax:268435456; do
  property="${pair%%:*}"
  expected="${pair#*:}"
  actual="$(systemctl --user show flightdemo.slice --property="${property}" --value)"
  if [[ "${actual}" != "${expected}" ]]; then
    echo "内存保护未生效：${property}=${actual}；拒绝启动。" >&2
    exit 1
  fi
done
echo "内存保护：项目共享 3 GiB 上限、256 MiB 交换空间；超限可能停止整组进程。" >&2
exec systemd-run --user --scope --quiet --slice=flightdemo.slice --property=OOMPolicy=kill -- "$@"

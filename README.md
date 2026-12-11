# K1/K2 Wi-Fi、IPTV 与基础路由固件

基于 Lean LEDE，使用同一份 `phicomm_k1k2.config` 构建：

| 设备 | 上游目标 | 固件分区上限 |
| --- | --- | --- |
| K1 | phicomm_psg1208 | 7872 KiB |
| K2 旧分区布局（原厂固件 v22.4 及以前） | phicomm_k2-v22.4 | 7872 KiB |
| K2 新分区布局（原厂固件 v22.5 及以后） | phicomm_k2-v22.5 | 7552 KiB |

保留双频 Wi-Fi、中文 LuCI 管理、IGMP proxy、防火墙和
[原作者 rtp2httpd](https://github.com/stackia/rtp2httpd) 3.17.2 及其 LuCI 页面。
程序保持原版功能，采用体积优先的编译选项。

合并配置还包含 dnsmasq-full（DHCP/DHCPv6、IPset/Nftset）、PPPoE 拨号、
IPv6 客户端及 RA/DHCPv6 服务、UPnP（miniupnpd-nftables）、uhttpd 配置页，
以及中文软件包管理页面（新版 luci-app-package-manager）和 ip-full 诊断工具。
保留 Dropbear SSH（RSA/Ed25519 密钥认证）、cron 定时任务、中文定时重启页面，
以及系统启动项管理、`/etc/rc.local` 和 procd 自定义开机服务。
仅提供定时重启功能，不预设重启时间；不内置任何个人公钥。
显式保留 OPKG，关闭上游新默认的 APK/OpenSSL 组合，避免额外引入 OpenSSL。
IPv6 保留旧设备中的 ip6tables、libip6tc、kmod-ipt-nat6 等兼容包，
防火墙仍由 firewall4/nftables 管理，不启用旧 firewall 服务。
不启用额外引入 wget/6in4 的 ipv6helper，也不包含 TurboACC、代理、DDNS、FTP 等插件。

上述补回路由功能的配置尚未重新编译，实际镜像体积以之后的云端构建为准。
本机 `.build/firmware/` 中已有镜像对应此前精简版，不包含本轮补回的软件包。

`customize.sh` 将 mt7620 的设备类型设为 basic，再按合并配置显式选择软件包，
避免继承主路由默认的整套插件，仅显式加入本项目需要的软件包。
同时启用上游 `small_flash`、`low_mem` 特性，使用适合小闪存和低内存设备的内核默认选项。
无线使用当前上游 rt2x00/mt76 驱动，不再混入旧 mt_wifi/mt76x2e 驱动。
`phicomm_k2.config` 是历史参考文件，不参与构建。

## 本机编译

宿主机需要 Docker、至少约 3 GiB 可用内存及足够的磁盘空间。
容器基于 Ubuntu 22.04，以普通用户执行编译，默认双线程，失败后单线程重试。
可传入 `BUILD_JOBS=1` 全程使用单线程。

```sh
mkdir -p .build
docker run -d --name k1k2-build --memory=3g --cpus=2 \
  -v "$PWD:/repo:ro" -v "$PWD/.build:/work" \
  ubuntu:22.04 bash /repo/scripts/local-build.sh
docker logs -f k1k2-build
```

镜像源无法连接时可换为 `docker.1ms.run/library/ubuntu:22.04`。
使用宿主机/局域网 Clash 代理时，可在容器参数中添加 `--network host`，
并传入 `-e http_proxy -e https_proxy`（先在宿主终端设置这两个环境变量）。
本机实测桥接网络访问 Clash 会出现 TLS 中断，宿主网络下 Git 连接正常。
完整构建日志在 `.build/build.log`，最终配置在 `.build/resolved.config`，
确认三种镜像均存在后复制至 `.build/firmware/`。
再次构建可复用 `.build/openwrt/` 中的工具链和下载目录。
脚本不会自动更新已有 LEDE checkout；需要更新时自行在该目录拉取源码。
已有 feeds 也会复用；传入 `UPDATE_FEEDS=1` 可主动更新。

## GitHub Actions

手动运行 `Build_OP_Phicomm_K1K2` 工作流，使用相同的合并配置。
`make defconfig` 后检查设备、无线、IPTV、拨号、IPv6 和管理页面必需选项；
编译后检查三种固件均已生成。
失败时保留 build.log、最终配置及可用的包清单，便于区分编译错误和镜像超限。
配置检查禁止 OpenSSL 和 APK 被上游默认选项重新选入，发现 OpenSSL 时会输出依赖线索。
编译后的镜像还需通过分区大小检查。

## 刷机与配置

K2 按实际闪存分区布局选择固件，名称中的 v22.4/v22.5 指原厂固件版本，
不是硬件版本。原厂升级至 v22.5 后新增 permanent_config 分区，固件起点由
0x50000 移到 0xa0000。旧 phicomm_psg1218a 目标对应 k2-v22.4。
已刷第三方固件或 Breed 时，以当前分区布局和引导配置为准。
本仓库不修改上游默认管理地址或密码。

IGMP proxy 的 upstream/downstream 接口、IPTV VLAN 和 rtp2httpd 的上游接口
需要根据实际网络配置；固件不预设运营商或 VLAN，也不自动改成桥接拓扑。
镜像生成只证明构建通过，无线、IGMP 转发及播放效果需要实机验证。

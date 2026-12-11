# K1/K2 OpenWrt 固件

基于 Lean LEDE，使用 `phicomm_k1k2.config` 合并构建 K1/K2。
只支持手动触发云端构建，每次跟进 LEDE、feeds 和 rtp2httpd 最新正式版。

## 功能

- 双频 Wi-Fi、中文 LuCI、PPPoE、IPv6、dnsmasq-full、UPnP。
- IPTV/IGMP、原作者 rtp2httpd、SSH 密钥登录、计划任务、定时重启和开机脚本。
- 保留 Lean 默认初始化设置，去除 Lua 兼容环境、OpenSSL、TurboACC 等额外组件。

rtp2httpd 在构建时从原作者下载并源码编译，仓库不保存其源码、页面或 IPK 副本。
实际版本和源码 SHA256 随产物中的 `rtp2httpd.buildinfo` 保存。

## 云端构建

在 [Actions](https://github.com/slipdaly/Build-OpenWrt-k1k2/actions) 中运行
`Build_OP_Phicomm_K1K2`，`luci_ref` 留空即可。完成后从 Artifacts 或 Releases 下载。

每种镜像独立校验，只发布通过校验的镜像；K2 v22.5 失败不阻塞其它可用机型。
失败信息见 `build-report.json` 和诊断产物。共享编译错误仍会终止发布。

## 固件选择

| 设备/分区布局 | 镜像名称中的标识 |
| --- | --- |
| K1 | `phicomm_psg1208` |
| K2 旧布局，原厂 v22.4 及以前 | `phicomm_k2-v22.4` |
| K2 新布局，原厂 v22.5 及以后 | `phicomm_k2-v22.5` |

K2 按实际分区布局选择；旧 `psg1218a` 对应 v22.4。IPTV 接口和 VLAN 需自行配置。

## 软件包

使用 OPKG/IPK，关闭不匹配的公共源并开启签名校验。
配套包和签名索引位于同一 Release 的 `ipk-repository.zip`，可自行托管或离线安装。
请勿混装其它构建的内核驱动包。

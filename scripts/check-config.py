"""Fail before compiling if upstream drops one of our essential selections."""
import pathlib
import sys

config = set(pathlib.Path(sys.argv[1]).read_text().splitlines())
required = [
    "SMALL_FLASH", "LOW_MEMORY_FOOTPRINT", "LUCI_LANG_zh_Hans",
    "TARGET_DEVICE_ramips_mt7620_DEVICE_phicomm_psg1208",
    "TARGET_DEVICE_ramips_mt7620_DEVICE_phicomm_k2-v22.4",
    "TARGET_DEVICE_ramips_mt7620_DEVICE_phicomm_k2-v22.5",
    "PACKAGE_kmod-rt2800-soc", "PACKAGE_kmod-mt76x2",
    "PACKAGE_wpad-basic-mbedtls", "PACKAGE_luci-layer2",
    "PACKAGE_igmpproxy", "KERNEL_IP_MROUTE",
    "PACKAGE_rtp2httpd", "PACKAGE_luci-app-rtp2httpd",
    "PACKAGE_luci-i18n-base-zh-cn", "PACKAGE_luci-i18n-rtp2httpd-zh-cn",
    "PACKAGE_firewall4", "PACKAGE_dnsmasq-full",
    "PACKAGE_dnsmasq_full_dhcp", "PACKAGE_dnsmasq_full_dhcpv6",
    "PACKAGE_dnsmasq_full_ipset", "PACKAGE_dnsmasq_full_nftset",
    "PACKAGE_luci-app-uhttpd", "PACKAGE_luci-i18n-uhttpd-zh-cn",
    "PACKAGE_luci-app-package-manager", "PACKAGE_luci-i18n-package-manager-zh-cn",
    "PACKAGE_ip-full", "PACKAGE_ppp", "PACKAGE_ppp-mod-pppoe",
    "PACKAGE_luci-proto-ppp", "IPV6", "PACKAGE_luci-proto-ipv6",
    "PACKAGE_odhcp6c", "PACKAGE_odhcpd-ipv6only", "PACKAGE_ip6tables",
    "PACKAGE_libip6tc", "PACKAGE_kmod-ip6tables", "PACKAGE_kmod-ipt-nat6",
    "PACKAGE_kmod-nf-ipt6", "PACKAGE_kmod-nf-log6",
    "PACKAGE_kmod-nf-nat6", "PACKAGE_kmod-nf-reject6",
    "PACKAGE_luci-app-upnp", "PACKAGE_luci-i18n-upnp-zh-cn",
    "PACKAGE_miniupnpd-nftables",
    "PACKAGE_dropbear", "DROPBEAR_RSA", "DROPBEAR_ED25519",
    "BUSYBOX_DEFAULT_CROND", "BUSYBOX_DEFAULT_CRONTAB",
    "PACKAGE_luci-mod-system", "PACKAGE_procd",
    "PACKAGE_luci-app-autoreboot", "PACKAGE_luci-i18n-autoreboot-zh-cn",
]
missing = [name for name in required if f"CONFIG_{name}=y" not in config]
if missing:
    sys.exit("Required config was dropped by defconfig: " + ", ".join(missing))
for name in ["luci-app-ssr-plus", "luci-app-turboacc", "mt_wifi", "kmod-mt76x2e",
             "libopenssl", "dnsmasq", "dnsmasq-dhcpv6", "firewall", "miniupnpd-iptables"]:
    if f"CONFIG_PACKAGE_{name}=y" in config:
        sys.exit("Unexpected package selected: " + name)
print("Required device, Wi-Fi, IPTV, routing and administration selections are present.")

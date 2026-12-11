These packages come from [stackia/rtp2httpd](https://github.com/stackia/rtp2httpd),
licensed GPL-2.0-or-later. Runtime files and LuCI resources were copied from
`openwrt-support` at tag `v3.17.2`. Makefiles use the upstream versioned package
definitions for 3.17.2, including the source SHA256.

The only program build adjustment is `MinSizeRel`, disabling aggressive
optimizations and enabling linker garbage collection for the small flash.
The original program's features remain enabled.

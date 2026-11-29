#!/system/bin/sh
#
# Pre-module loader hook for Redmi Note 12 Turbo (marble).
# Runs before KernelModuleLoader::Load_Vendor_Modules() on both 5.10 and 6.6 ROMs.
#

LOGF=/tmp/recovery.log
KVER=$(uname -r 2>/dev/null)
echo "I:beforemodules: running on kernel ${KVER:-unknown}" >> "$LOGF"

# Check if any touchscreen input device with ABS_MT_POSITION_X (bit 53) is registered.
has_touch_input() {
    for absf in /sys/class/input/input*/capabilities/abs; do
        [ -r "$absf" ] || continue
        if awk '
            {
                n = split($0, a, /[ \t]+/)
                if (n < 1) next
                h = tolower(a[n])
                if (length(h) >= 14 && index("2367abef", substr(h, length(h) - 13, 1)) > 0)
                    found = 1
            }
            END { exit(found ? 0 : 1) }
        ' "$absf" 2>/dev/null; then
            return 0
        fi
    done
    return 1
}

goodix_probed() {
    [ -d /sys/devices/platform/goodix_ts.0 ] || [ -d /proc/goodix_ts ]
}

# Only unload unprobed Goodix modules when NO touch input device is registered yet.
# Ported ROMs may expose touch under different sysfs paths, so never unload an active touch driver.
if ! has_touch_input; then
    for mod in goodix_ts goodix_core; do
        if grep -q "^${mod} " /proc/modules 2>/dev/null && ! goodix_probed; then
            if rmmod "$mod" 2>/dev/null; then
                echo "I:beforemodules: unloaded unprobed ${mod} for clean reload" >> "$LOGF"
            else
                echo "W:beforemodules: failed to unload ${mod}" >> "$LOGF"
            fi
        fi
    done
fi

exit 0

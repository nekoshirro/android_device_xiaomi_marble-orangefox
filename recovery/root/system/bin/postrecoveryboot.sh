#!/system/bin/sh
#
# Post-recovery-boot hook for Redmi Note 12 Turbo (marble).
# Ensures touchscreen (across stock and ported 5.10/6.6 ROMs),
# PM8350C flashlight (leds-qti-flash), and OLED backlight are operational.
#

LOGF=/tmp/recovery.log
DLKM_MNT=/tmp/fox_vendor_dlkm
VENDOR_MNT=/tmp/fox_vendor
ODM_MNT=/tmp/fox_odm
FW_STAGE=/tmp/fox_rom_fw
DLKM_MOUNTED=0
VENDOR_MOUNTED=0
ODM_MOUNTED=0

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

mount_logical_ro() {
    local name="$1"
    local mnt="$2"
    local slot
    slot=$(getprop ro.boot.slot_suffix 2>/dev/null)
    mkdir -p "$mnt" 2>/dev/null
    for dev in \
        "/dev/block/mapper/${name}${slot}" \
        "/dev/block/mapper/${name}"; do
        if [ -b "$dev" ] && mount -o ro "$dev" "$mnt" 2>/dev/null; then
            return 0
        fi
    done
    return 1
}

mount_rom_sources() {
    if [ "$DLKM_MOUNTED" -eq 0 ]; then
        if [ -d /vendor_dlkm/lib/modules ] && [ -n "$(ls -A /vendor_dlkm/lib/modules 2>/dev/null)" ]; then
            :
        elif mount_logical_ro vendor_dlkm "$DLKM_MNT"; then
            DLKM_MOUNTED=1
        elif mount /vendor_dlkm 2>/dev/null; then
            DLKM_MOUNTED=2
        fi
    fi

    if [ "$VENDOR_MOUNTED" -eq 0 ] && mount_logical_ro vendor "$VENDOR_MNT"; then
        VENDOR_MOUNTED=1
    fi

    if [ "$ODM_MOUNTED" -eq 0 ] && mount_logical_ro odm "$ODM_MNT"; then
        ODM_MOUNTED=1
    fi
}

stage_rom_firmware() {
    mkdir -p "$FW_STAGE" 2>/dev/null
    for fwdir in \
        "${VENDOR_MNT}/firmware" \
        "${VENDOR_MNT}/firmware/tp" \
        "${ODM_MNT}/firmware" \
        "${ODM_MNT}/firmware/tp"; do
        [ -d "$fwdir" ] || continue
        for item in "$fwdir"/*; do
            [ -e "$item" ] || continue
            base=$(basename "$item")
            [ -e "${FW_STAGE}/${base}" ] || ln -s "$item" "${FW_STAGE}/${base}" 2>/dev/null
        done
    done
}

cleanup_mounts() {
    rm -rf "$FW_STAGE" 2>/dev/null
    if [ "$DLKM_MOUNTED" -eq 1 ]; then
        umount "$DLKM_MNT" 2>/dev/null
        rmdir "$DLKM_MNT" 2>/dev/null
        DLKM_MOUNTED=0
    elif [ "$DLKM_MOUNTED" -eq 2 ]; then
        umount /vendor_dlkm 2>/dev/null
        DLKM_MOUNTED=0
    fi
    if [ "$VENDOR_MOUNTED" -eq 1 ]; then
        umount "$VENDOR_MNT" 2>/dev/null
        rmdir "$VENDOR_MNT" 2>/dev/null
        VENDOR_MOUNTED=0
    fi
    if [ "$ODM_MOUNTED" -eq 1 ]; then
        umount "$ODM_MNT" 2>/dev/null
        rmdir "$ODM_MNT" 2>/dev/null
        ODM_MOUNTED=0
    fi
}

is_touch_ko() {
    local b="$1"
    case "$b" in
        *3626*|*_fp*|*fod*|*health*|*usb*|*ps2*|*dummy*|*hid*|*key*|*audio*)
            return 1
            ;;
        goodix*.ko|focaltech*.ko|fts_touch*.ko|oplus_bsp_tp*.ko|*gt99*.ko|*berlin*.ko|*touch*.ko)
            return 0
            ;;
    esac
    return 1
}

find_rom_module() {
    local ko_file="${1}.ko"
    local kver
    kver=$(uname -r 2>/dev/null)

    for base in \
        "/lib/modules/${kver}" \
        "/lib/modules" \
        "/vendor_dlkm/lib/modules/${kver}" \
        "/vendor_dlkm/lib/modules" \
        "${DLKM_MNT}/lib/modules/${kver}" \
        "${DLKM_MNT}/lib/modules" \
        "${VENDOR_MNT}/lib/modules/${kver}" \
        "${VENDOR_MNT}/lib/modules"; do
        [ -n "$base" ] || continue
        if [ -f "${base}/${ko_file}" ]; then
            echo "${base}/${ko_file}"
            return 0
        fi
    done

    for base in /lib/modules /vendor_dlkm/lib/modules "${DLKM_MNT}/lib/modules" "${VENDOR_MNT}/lib/modules"; do
        for candidate in "${base}"/*/"${ko_file}"; do
            if [ -f "$candidate" ]; then
                echo "$candidate"
                return 0
            fi
        done
    done
    return 1
}

load_rom_module() {
    local mod_name="$1"
    local ko=""

    ko=$(find_rom_module "$mod_name")
    if [ -z "$ko" ]; then
        mount_rom_sources
        ko=$(find_rom_module "$mod_name")
    fi

    if [ -n "$ko" ]; then
        local dir modprobe_bin=""
        dir=$(dirname "$ko")
        if [ -x /system/bin/modprobe ]; then
            modprobe_bin="/system/bin/modprobe"
        elif command -v modprobe >/dev/null 2>&1; then
            modprobe_bin="modprobe"
        fi
        if [ -f "${dir}/modules.dep" ] && [ -n "$modprobe_bin" ]; then
            if "$modprobe_bin" -d "$dir" "$mod_name" 2>/dev/null; then
                echo "I:postrecoveryboot: modprobed ${mod_name} from ${dir}" >> "$LOGF"
                return 0
            fi
        fi
        if insmod "$ko" 2>/dev/null; then
            echo "I:postrecoveryboot: loaded ${ko}" >> "$LOGF"
            return 0
        fi
    fi
    return 1
}

collect_touch_kos() {
    local kver
    kver=$(uname -r 2>/dev/null)
    for base in \
        "/lib/modules/${kver}" \
        "/lib/modules" \
        "/vendor_dlkm/lib/modules/${kver}" \
        "/vendor_dlkm/lib/modules" \
        "${DLKM_MNT}/lib/modules/${kver}" \
        "${DLKM_MNT}/lib/modules" \
        "${VENDOR_MNT}/lib/modules/${kver}" \
        "${VENDOR_MNT}/lib/modules"; do
        [ -d "$base" ] || continue
        for ko in "${base}"/*.ko "${base}"/*/*.ko; do
            [ -f "$ko" ] || continue
            if is_touch_ko "$(basename "$ko")"; then
                echo "$ko"
            fi
        done
    done
}

reload_touch() {
    local force_reload="$1"
    local touch_kos=""
    local loaded_any=0

    mount_rom_sources
    stage_rom_firmware

    touch_kos=$(collect_touch_kos)
    if [ -z "$touch_kos" ]; then
        echo "W:postrecoveryboot: no touch .ko found; skipping reload" >> "$LOGF"
        return 1
    fi

    if [ "$force_reload" = "1" ]; then
        rmmod goodix_ts 2>/dev/null
        rmmod goodix_core 2>/dev/null
    fi

    # Load common touch framework/panel dependencies first.
    for dep in panel_event_notifier xiaomi_touch; do
        load_rom_module "$dep" >/dev/null 2>&1 || true
    done

    for ko in $touch_kos; do
        local bname mname dir
        bname=$(basename "$ko")
        mname="${bname%.ko}"
        dir=$(dirname "$ko")
        [ "$mname" = "xiaomi_touch" ] && continue

        if grep -q "^${mname} " /proc/modules 2>/dev/null; then
            continue
        fi

        local modprobe_bin=""
        if [ -x /system/bin/modprobe ]; then
            modprobe_bin="/system/bin/modprobe"
        elif command -v modprobe >/dev/null 2>&1; then
            modprobe_bin="modprobe"
        fi
        if [ -f "${dir}/modules.dep" ] && [ -n "$modprobe_bin" ]; then
            if "$modprobe_bin" -d "$dir" "$mname" 2>/dev/null; then
                echo "I:postrecoveryboot: modprobed ${mname} from ${dir}" >> "$LOGF"
                loaded_any=1
                continue
            fi
        fi
        if insmod "$ko" 2>/dev/null; then
            echo "I:postrecoveryboot: insmod ${ko}" >> "$LOGF"
            loaded_any=1
        fi
    done

    if [ "$loaded_any" -eq 1 ]; then
        # Wait up to 3 seconds for async request_firmware_nowait() to register input device
        # before temporary ROM firmware mounts are torn down.
        local tries=0
        while [ "$tries" -lt 15 ]; do
            if has_touch_input; then
                echo "I:postrecoveryboot: touch input ready" >> "$LOGF"
                return 0
            fi
            usleep 200000 2>/dev/null || sleep 1
            tries=$((tries + 1))
        done
    fi
    return 0
}

# 1. Recover touchscreen if no touch input is registered or Goodix IRQ is stuck disabled
force_goodix_reload=0
for f in /sys/devices/platform/goodix_ts*/irq_info; do
    [ -r "$f" ] || continue
    if grep -q "state:disabled" "$f" 2>/dev/null; then
        echo "I:postrecoveryboot: Goodix IRQ disabled, re-probing touch" >> "$LOGF"
        force_goodix_reload=1
    fi
    break
done

if ! has_touch_input || [ "$force_goodix_reload" -eq 1 ]; then
    reload_touch "$force_goodix_reload"
fi

# 2. Ensure PM8350C flashlight driver is loaded on modular 6.6 kernels
if [ ! -e /sys/class/leds/led:torch_0/brightness ]; then
    load_rom_module leds-qti-flash
fi

# 3. Ensure OLED backlight is not left at 0 after early DRM bring-up
BL=/sys/class/backlight/panel0-backlight/brightness
if [ -r "$BL" ] && [ -w "$BL" ]; then
    cur_bl=$(cat "$BL" 2>/dev/null)
    if [ "${cur_bl:-0}" -eq 0 ] 2>/dev/null; then
        echo 420 > "$BL" 2>/dev/null
    fi
fi

cleanup_mounts
exit 0

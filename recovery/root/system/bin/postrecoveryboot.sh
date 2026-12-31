#!/system/bin/sh
#
# Post-recovery-boot hook for Redmi Note 12 Turbo (marble).
# Ensures touchscreen (across stock, OSS, and ported 5.10/6.6 ROMs),
# PM8350C flashlight (leds-qti-flash), and OLED backlight are operational.
#

MODE="${1:-}"
LOGF=/tmp/recovery.log
DLKM_MNT=/tmp/fox_vendor_dlkm
VENDOR_MNT=/tmp/fox_vendor
ODM_MNT=/tmp/fox_odm
FW_STAGE=/tmp/fox_rom_fw
DLKM_MOUNTED=0
VENDOR_MOUNTED=0
ODM_MOUNTED=0

canonical_mod_name() {
    local name
    name=$(basename "$1")
    name="${name%.ko}"
    echo "$name" | tr '-' '_'
}

mod_is_loaded() {
    local mname
    mname=$(canonical_mod_name "$1")
    grep -q "^${mname} " /proc/modules 2>/dev/null
}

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

wait_for_touch_input() {
    local max_tries="${1:-25}"
    local tries=0
    while [ "$tries" -lt "$max_tries" ]; do
        if has_touch_input; then
            return 0
        fi
        usleep 200000 2>/dev/null || sleep 1
        tries=$((tries + 1))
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

    if [ "$VENDOR_MOUNTED" -eq 0 ]; then
        if { [ -d /vendor/lib/modules ] && [ -n "$(ls -A /vendor/lib/modules 2>/dev/null)" ]; } || \
           { [ -d /vendor/firmware ] && [ -n "$(ls -A /vendor/firmware 2>/dev/null)" ]; }; then
            :
        elif mount_logical_ro vendor "$VENDOR_MNT"; then
            VENDOR_MOUNTED=1
        fi
    fi

    if [ "$ODM_MOUNTED" -eq 0 ] && mount_logical_ro odm "$ODM_MNT"; then
        ODM_MOUNTED=1
    fi
}

stage_rom_firmware() {
    mkdir -p "$FW_STAGE" 2>/dev/null
    for fwdir in \
        "/vendor/firmware" \
        "/vendor/firmware/tp" \
        "/odm/firmware" \
        "/odm/firmware/tp" \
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

    for root in "/vendor/firmware" "/odm/firmware" "${VENDOR_MNT}/firmware" "${ODM_MNT}/firmware"; do
        [ -d "$root" ] || continue
        for sub in "$root"/*; do
            [ -d "$sub" ] || continue
            for item in "$sub"/*.bin "$sub"/*.cfg "$sub"/*.img "$sub"/*.fw; do
                [ -e "$item" ] || continue
                base=$(basename "$item")
                [ -e "${FW_STAGE}/${base}" ] || ln -s "$item" "${FW_STAGE}/${base}" 2>/dev/null
            done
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

is_excluded_ko() {
    case "$1" in
        *3626*|*_fp*|*fod*|*health*|*usb*|*ps2*|*dummy*|*hid*|*key*|*audio*)
            return 0
            ;;
    esac
    return 1
}

is_touch_ko() {
    local b="$1"
    if is_excluded_ko "$b"; then
        return 1
    fi
    case "$b" in
        goodix*.ko|focaltech*.ko|fts_touch*.ko|oplus_bsp_tp*.ko|*gt99*.ko|*9916*.ko|*berlin*.ko|*touch*.ko)
            return 0
            ;;
    esac
    return 1
}

collect_all_module_dirs() {
    local kver
    kver=$(uname -r 2>/dev/null)
    for base in \
        "/vendor_dlkm/lib/modules/${kver}" \
        "/vendor_dlkm/lib/modules" \
        "${DLKM_MNT}/lib/modules/${kver}" \
        "${DLKM_MNT}/lib/modules" \
        "/vendor/lib/modules/${kver}" \
        "/vendor/lib/modules" \
        "${VENDOR_MNT}/lib/modules/${kver}" \
        "${VENDOR_MNT}/lib/modules" \
        "/odm/lib/modules/${kver}" \
        "/odm/lib/modules" \
        "${ODM_MNT}/lib/modules/${kver}" \
        "${ODM_MNT}/lib/modules" \
        "/lib/modules/${kver}" \
        "/lib/modules"; do
        [ -d "$base" ] || continue
        echo "$base"
        for sub in "${base}"/*; do
            [ -d "$sub" ] && echo "$sub"
        done
    done
}

find_rom_module() {
    local ko_file="${1}.ko"
    for dir in $(collect_all_module_dirs); do
        if [ -f "${dir}/${ko_file}" ]; then
            echo "${dir}/${ko_file}"
            return 0
        fi
    done
    return 1
}

load_rom_module() {
    local mod_name="$1"
    local ko=""

    if mod_is_loaded "$mod_name"; then
        return 0
    fi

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

try_load_exact_ko() {
    local ko_path="$1"
    local unload_first="${2:-0}"
    local mname dir modprobe_bin=""

    [ -f "$ko_path" ] || return 1
    mname=$(canonical_mod_name "$ko_path")
    dir=$(dirname "$ko_path")

    if [ "$unload_first" = "1" ] && mod_is_loaded "$mname"; then
        if rmmod "$mname" 2>/dev/null; then
            echo "I:postrecoveryboot: unloaded ${mname} before reloading ${ko_path}" >> "$LOGF"
        else
            echo "W:postrecoveryboot: failed to unload ${mname}" >> "$LOGF"
        fi
    fi

    # Load exact .ko path first so identically named modules in different
    # partitions (e.g. Melt goodix_9916r vs OSS goodix_berlin_driver) are not shadowed.
    if insmod "$ko_path" 2>/dev/null; then
        echo "I:postrecoveryboot: insmod ${ko_path}" >> "$LOGF"
        return 0
    fi

    if [ -x /system/bin/modprobe ]; then
        modprobe_bin="/system/bin/modprobe"
    elif command -v modprobe >/dev/null 2>&1; then
        modprobe_bin="modprobe"
    fi
    if [ -f "${dir}/modules.dep" ] && [ -n "$modprobe_bin" ]; then
        "$modprobe_bin" -d "$dir" "$mname" 2>/dev/null || true
        if mod_is_loaded "$mname"; then
            echo "I:postrecoveryboot: modprobed ${mname} from ${dir}" >> "$LOGF"
            return 0
        fi
        if insmod "$ko_path" 2>/dev/null; then
            echo "I:postrecoveryboot: insmod ${ko_path}" >> "$LOGF"
            return 0
        fi
    fi
    return 1
}

collect_touch_kos() {
    for dir in $(collect_all_module_dirs); do
        for ko in "${dir}"/*.ko; do
            [ -f "$ko" ] || continue
            if is_touch_ko "$(basename "$ko")"; then
                echo "$ko"
            fi
        done
    done
}

is_touch_dt_candidate() {
    local dev_name="$1"
    local compat="$2"
    case "$dev_name" in
        spi0.*)
            return 0
            ;;
    esac
    case "$compat" in
        *goodix*|*gt99*|*9916*|*berlin*|*touch*|*focal*|*fts*|*novatek*|*nt36*|*synap*|*oplus*|*himax*|*ilitek*|*chipone*|*st,*)
            return 0
            ;;
    esac
    return 1
}

try_bind_unbound_touch_by_dt() {
    local dev dev_name compat ko bname
    local all_dirs
    all_dirs=$(collect_all_module_dirs)

    for dev in /sys/bus/spi/devices/* /sys/bus/i2c/devices/*; do
        [ -e "$dev" ] || continue
        [ ! -e "${dev}/driver" ] || continue
        [ -r "${dev}/of_node/compatible" ] || continue
        dev_name=$(basename "$dev")

        for compat in $(tr '\000' '\n' < "${dev}/of_node/compatible" 2>/dev/null); do
            [ -n "$compat" ] || continue
            is_touch_dt_candidate "$dev_name" "$compat" || continue

            for dir in $all_dirs; do
                for ko in "${dir}"/*.ko; do
                    [ -f "$ko" ] || continue
                    bname=$(basename "$ko")
                    is_excluded_ko "$bname" && continue
                    if tr '\000' '\n' < "$ko" 2>/dev/null | grep -Fqx "$compat"; then
                        echo "I:postrecoveryboot: matched DT ${compat} (${dev_name}) -> ${ko}" >> "$LOGF"
                        if try_load_exact_ko "$ko" 1; then
                            if wait_for_touch_input 15; then
                                echo "I:postrecoveryboot: touch input ready via DT match (${compat} -> ${ko})" >> "$LOGF"
                                return 0
                            fi
                        fi
                    fi
                done
            done
        done
    done
    return 1
}

dump_touch_diagnostics() {
    echo "W:postrecoveryboot: touch input still missing; dumping diagnostics" >> "$LOGF"
    for dev in /sys/bus/spi/devices/*; do
        [ -e "$dev" ] || continue
        local drv="UNBOUND" compat=""
        [ -e "${dev}/driver" ] && drv=$(basename "$(readlink -f "${dev}/driver" 2>/dev/null)")
        [ -r "${dev}/of_node/compatible" ] && compat=$(tr '\000' ',' < "${dev}/of_node/compatible" 2>/dev/null)
        echo "I:postrecoveryboot: diag spi $(basename "$dev") drv=${drv} compat=${compat}" >> "$LOGF"
    done
    for ko in $(collect_touch_kos); do
        local comp_list
        comp_list=$(tr '\000' '\n' < "$ko" 2>/dev/null | grep -E "^(goodix|focaltech|fts|oplus|novatek|synaptics)," | tr '\n' ',')
        echo "I:postrecoveryboot: diag ko ${ko} compat=${comp_list}" >> "$LOGF"
    done
    grep -iE "touch|tp|goodix|gt99|9916|berlin|fts|focal|nt36|synap|oplus|xiaomi|panel" /proc/modules 2>/dev/null | while read -r line; do
        echo "I:postrecoveryboot: diag mod ${line}" >> "$LOGF"
    done
    dmesg 2>/dev/null | grep -iE "goodix|gtp|touch|spi_geni|spi0" | tail -n 15 | while read -r line; do
        echo "I:postrecoveryboot: diag dmesg ${line}" >> "$LOGF"
    done
}

reload_touch() {
    local force_reload="$1"
    local touch_kos=""
    local seen_paths=""
    local ko bname mname

    mount_rom_sources
    stage_rom_firmware

    # Load common touch framework/panel dependencies first.
    for dep in panel_event_notifier xiaomi_touch; do
        load_rom_module "$dep" >/dev/null 2>&1 || true
    done

    # Phase A: Match unbound SPI/I2C DT compatible strings directly to exact .ko files.
    if [ "$force_reload" != "1" ] && ! has_touch_input; then
        if try_bind_unbound_touch_by_dt; then
            return 0
        fi
    fi

    # Phase B: Fallback clean unload & reload across all distinct touch .ko paths.
    touch_kos=$(collect_touch_kos)
    if [ -z "$touch_kos" ]; then
        echo "W:postrecoveryboot: no touch .ko found; skipping reload" >> "$LOGF"
        dump_touch_diagnostics
        return 1
    fi

    if [ "$force_reload" = "1" ]; then
        rmmod goodix_ts 2>/dev/null
        rmmod goodix_core 2>/dev/null
    fi

    for ko in $touch_kos; do
        case "$seen_paths" in
            *"|${ko}|"*) continue ;;
        esac
        seen_paths="${seen_paths}|${ko}|"

        bname=$(basename "$ko")
        mname=$(canonical_mod_name "$bname")
        [ "$mname" = "xiaomi_touch" ] && continue

        if try_load_exact_ko "$ko" 1; then
            if wait_for_touch_input 25; then
                echo "I:postrecoveryboot: touch input ready (${ko})" >> "$LOGF"
                return 0
            fi
        fi
    done

    if ! has_touch_input; then
        dump_touch_diagnostics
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

if [ "$MODE" = "--touch-only" ]; then
    cleanup_mounts
    exit 0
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

# 4. Preserve any kernel pstore ramoops logs for bootloop/panic debugging
capture_pstore_logs() {
    local out_dir=/tmp/pstore
    local found=0
    mkdir -p "$out_dir" 2>/dev/null || return 0
    for f in /sys/fs/pstore/console-ramoops-0 /sys/fs/pstore/console-ramoops \
             /sys/fs/pstore/dmesg-ramoops-0 /sys/fs/pstore/dmesg-ramoops \
             /sys/fs/pstore/pmsg-ramoops-0; do
        [ -r "$f" ] || continue
        [ -s "$f" ] || continue
        local bn
        bn=$(basename "$f")
        cp "$f" "$out_dir/$bn" 2>/dev/null && found=1
        echo "I:pstore: captured $f ($(wc -c < "$f" 2>/dev/null || echo 0) bytes) -> $out_dir/$bn" >> "$LOGF"
    done
    if [ "$found" -eq 1 ] && [ -s "$out_dir/console-ramoops-0" ]; then
        echo "I:pstore: === last 200 lines of console-ramoops-0 ===" >> "$LOGF"
        tail -n 200 "$out_dir/console-ramoops-0" >> "$LOGF" 2>/dev/null || true
        echo "I:pstore: === end console-ramoops-0 ===" >> "$LOGF"
    elif [ "$found" -eq 1 ] && [ -s "$out_dir/dmesg-ramoops-0" ]; then
        echo "I:pstore: === last 200 lines of dmesg-ramoops-0 ===" >> "$LOGF"
        tail -n 200 "$out_dir/dmesg-ramoops-0" >> "$LOGF" 2>/dev/null || true
        echo "I:pstore: === end dmesg-ramoops-0 ===" >> "$LOGF"
    fi
}
capture_pstore_logs

cleanup_mounts
exit 0

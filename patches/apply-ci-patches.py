#!/usr/bin/env python3
"""Apply build-time CI patches to the synced OrangeFox source tree."""

import pathlib
import sys


def replace_unique(
    path: pathlib.Path,
    anchor: str,
    replacement: str,
    marker: str,
    *,
    expected_count: int = 1,
    optional: bool = False,
) -> None:
    if not path.is_file():
        if optional:
            print(f"WARN: {path} not found; skipping optional patch")
            return
        print(f"ERROR: {path} not found", file=sys.stderr)
        sys.exit(1)

    src = path.read_text(encoding="utf-8")
    if marker in src:
        print(f"Already patched: {path} ({marker[:48]}...)")
        return

    count = src.count(anchor)
    if count != expected_count:
        if optional:
            print(f"WARN: expected {expected_count} anchor(s) in {path}, found {count}; skipping")
            return
        print(
            f"ERROR: expected {expected_count} anchor(s) in {path}, found {count}:\n{anchor}",
            file=sys.stderr,
        )
        sys.exit(1)

    path.write_text(src.replace(anchor, replacement), encoding="utf-8")
    print(f"Patched {path} ({count} replacement(s))")


def patch_soong(build_dir: pathlib.Path) -> None:
    anchor = "\tinvocationEnv := make(map[string]string)\n"
    patch = (
        anchor
        + '\tfor _, k := range []string{"GOMEMLIMIT", "GOGC", "GOMAXPROCS"} {\n'
        + '\t\tif v := os.Getenv(k); v != "" {\n'
        + "\t\t\tinvocationEnv[k] = v\n"
        + "\t\t}\n"
        + "\t}\n"
    )
    replace_unique(
        build_dir / "build/soong/ui/build/soong.go",
        anchor,
        patch,
        "GOMEMLIMIT",
        optional=True,
    )


def patch_recovery(build_dir: pathlib.Path) -> None:
    rec = build_dir / "bootable/recovery"

    # 1. Custom console banner in TWFunc::Welcome_Message()
    replace_unique(
        rec / "twrp-functions.cpp",
        '    gui_print("--------------------------\\n");\n    Fox_Has_Welcomed++;\n',
        '    gui_print("\\n");\n'
        '    gui_print_color("green", "Powered by Hafidz Muzakky!\\n");\n'
        '    gui_print("--------------------------\\n");\n'
        '    Fox_Has_Welcomed++;\n',
        'Powered by Hafidz Muzakky!',
    )

    replace_unique(
        rec / "twrp-functions.cpp",
        '    gui_print("[Branch]    : %s\\n", OF_CURRENT_BRANCH);\n',
        '    // [Branch] line omitted\n',
        '// [Branch] line omitted',
    )

    replace_unique(
        rec / "twrp-functions.cpp",
        '    if (uppercase(FOX_BUILD) == "UNOFFICIAL")\n'
        '        gui_msg(Msg(msg::kWarning, "fox_build_type_unofficial=[Build type]: Unofficial. No official support for unofficial builds"));\n'
        '    else {\n'
        '        gui_msg(Msg("fox_build_type=[Build type]: {1}")(FOX_BUILD_TYPE));\n'
        '        if (uppercase(FOX_BUILD_TYPE) == "BETA" || uppercase(FOX_BUILD_TYPE) == "STABLE") {\n'
        '            string tg_link = "https://t.me/OrangeFoxChat";\n'
        '            gui_msg(Msg("fox_support=[Support]   : {1}")(tg_link.c_str()));\n'
        '        } else {\n'
        '            gui_msg(Msg(msg::kWarning, "fox_nosupport=[Support]   : No official support for unknown builds"));\n'
        '        }\n'
        '    }\n',
        '    // [Support] line omitted\n'
        '    gui_msg(Msg("fox_build_type=[Build type]: {1}")(FOX_BUILD_TYPE));\n',
        '// [Support] line omitted',
    )

    # 2. Sync Skip snapshot creation props at startup
    replace_unique(
        rec / "twrp-functions.cpp",
        '  TWFunc::Welcome_Message();\n',
        '  TWFunc::Welcome_Message();\n'
        '  TWFunc::Fox_Property_Set("ro.virtual_ab.skip_snapshot_check",\n'
        '    DataManager::GetIntValue("of_vab_skip_snapshot") ? "true" : "false");\n'
        '  TWFunc::Fox_Property_Set("ro.virtual_ab.skip_snapshot_creation",\n'
        '    DataManager::GetIntValue("of_vab_skip_snapshot") ? "true" : "false");\n',
        'ro.virtual_ab.skip_snapshot_creation',
    )

    # 3. Default of_vab_skip_snapshot setting to 1 (prevents 6.6->5.10 VAB COW boot failures)
    replace_unique(
        rec / "data.cpp",
        '  mPersist.SetValue(TW_AUTO_REFLASHTWRP_VAR, "1");\n',
        '  mPersist.SetValue(TW_AUTO_REFLASHTWRP_VAR, "1");\n'
        '  mPersist.SetValue("of_vab_skip_snapshot", "1");\n',
        '"of_vab_skip_snapshot"',
    )

    # 4. Skip Check_Pending_Merges when /metadata/ota/state does not exist
    replace_unique(
        rec / "partitionmanager.cpp",
        'bool TWPartitionManager::Check_Pending_Merges() {\n',
        'bool TWPartitionManager::Check_Pending_Merges() {\n'
        '\tif (!TWFunc::Path_Exists("/metadata/ota/state"))\n'
        '\t\treturn true;\n',
        '/metadata/ota/state',
    )

    # 4b. Unlink stale or non-dm symlinks in /dev/block/mapper/ during Unmap_Super_Devices()
    replace_unique(
        rec / "partitionmanager.cpp",
        '\t\t\t\tif (strcmp(partition.c_str(),"userdata") != 0){\n'
        '\t\t\t\t\tLOGINFO("removing dynamic partition: %s\\n", partition.c_str());\n'
        '\t\t\t\t\tdestroyed = DestroyLogicalPartition(partition);\n'
        '\t\t\t\t\tif (!destroyed) {\n'
        '\t\t\t\t\t\tclosedir(d);\n'
        '\t\t\t\t\t\treturn false;\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t}\n',
        '\t\t\t\tif (strcmp(partition.c_str(),"userdata") != 0){\n'
        '\t\t\t\t\tstd::string full_path = block_path + partition;\n'
        '\t\t\t\t\tchar* resolved = realpath(full_path.c_str(), nullptr);\n'
        '\t\t\t\t\tbool is_active_dm = false;\n'
        '\t\t\t\t\tif (resolved != nullptr) {\n'
        '\t\t\t\t\t\tstd::string resolved_str(resolved);\n'
        '\t\t\t\t\t\tfree(resolved);\n'
        '\t\t\t\t\t\tif (android::base::StartsWith(resolved_str, "/dev/block/dm-")) {\n'
        '\t\t\t\t\t\t\tstd::string dm_dev = resolved_str.substr(strlen("/dev/block/"));\n'
        '\t\t\t\t\t\t\tstd::string dm_name;\n'
        '\t\t\t\t\t\t\tif (android::base::ReadFileToString("/sys/block/" + dm_dev + "/dm/name", &dm_name)) {\n'
        '\t\t\t\t\t\t\t\tis_active_dm = (android::base::Trim(dm_name) == partition);\n'
        '\t\t\t\t\t\t\t}\n'
        '\t\t\t\t\t\t}\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t\tif (!is_active_dm) {\n'
        '\t\t\t\t\t\tLOGINFO("removing stale mapper symlink: %s\\n", partition.c_str());\n'
        '\t\t\t\t\t\tunlink(full_path.c_str());\n'
        '\t\t\t\t\t\tcontinue;\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t\tLOGINFO("removing dynamic partition: %s\\n", partition.c_str());\n'
        '\t\t\t\t\tdestroyed = DestroyLogicalPartition(partition);\n'
        '\t\t\t\t\tif (!destroyed) {\n'
        '\t\t\t\t\t\tclosedir(d);\n'
        '\t\t\t\t\t\treturn false;\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t}\n',
        'removing stale mapper symlink:',
    )

    # 5. Propagate Skip snapshot creation props right before A/B payload flash
    replace_unique(
        rec / "twrpinstall/twinstall.cpp",
        '\t\t\tTWFunc::IsRecoveryOverwritten(true);\n',
        '\t\t\tbool skip_snapshot = (DataManager::GetIntValue("of_vab_skip_snapshot") == 1);\n'
        '\t\t\tTWFunc::Fox_Property_Set("ro.virtual_ab.skip_snapshot_check", skip_snapshot ? "true" : "false");\n'
        '\t\t\tTWFunc::Fox_Property_Set("ro.virtual_ab.skip_snapshot_creation", skip_snapshot ? "true" : "false");\n'
        '\t\t\tTWFunc::IsRecoveryOverwritten(true);\n',
        'bool skip_snapshot =',
    )

    # 6. Add UI string and checkboxes on Install ZIP, Install Queue, and ADB Sideload pages
    replace_unique(
        rec / "gui/theme/common/languages/en.xml",
        '\t</resources>\n</language>\n',
        '\t\t<string name="vab_skip_snapshot">Skip snapshot creation</string>\n'
        '\t</resources>\n</language>\n',
        'name="vab_skip_snapshot"',
    )

    checkbox_anchor = (
        '\t\t\t\t<listitem name="{@inject_twrp_chk}">\n'
        '\t\t\t\t\t<condition var1="tw_has_injecttwrp" var2="1"/>\n'
        '\t\t\t\t\t<data variable="tw_inject_after_zip"/>\n'
        '\t\t\t\t</listitem>\n'
    )
    checkbox_addition = (
        checkbox_anchor
        + '\t\t\t\t<listitem name="{@vab_skip_snapshot=Skip snapshot creation}">\n'
        + '\t\t\t\t\t<condition var1="fox_vab_device" var2="1"/>\n'
        + '\t\t\t\t\t<data variable="of_vab_skip_snapshot"/>\n'
        + '\t\t\t\t</listitem>\n'
    )
    replace_unique(
        rec / "gui/theme/portrait_hdpi/pages/install.xml",
        checkbox_anchor,
        checkbox_addition,
        "of_vab_skip_snapshot",
        expected_count=2,
    )
    replace_unique(
        rec / "gui/theme/portrait_hdpi/pages/advanced.xml",
        checkbox_anchor,
        checkbox_addition,
        "of_vab_skip_snapshot",
    )

    # 6b. Universal ROM module & touch discovery across /vendor/lib/modules and subdirs
    kml = rec / "kernel_module_loader.cpp"
    replace_unique(
        kml,
        "#ifdef OF_LOAD_ROM_MODULES\n#include <algorithm>\n",
        "#ifdef OF_LOAD_ROM_MODULES\n#include <algorithm>\n#include <cctype>\n",
        "#include <cctype>",
    )

    replace_unique(
        kml,
        "// Loads the ROM's recovery module list and TW_LOAD_VENDOR_MODULES from the\n"
        "// ROM's own module directories. Order, dependencies and blocklist are the ROM's.\n"
        "static int Load_Rom_Modules(const std::string& kernel_release) {\n",
        "static bool Touch_Input_Ready() {\n"
        "\tDIR* d = opendir(\"/sys/class/input\");\n"
        "\tif (!d)\n"
        "\t\treturn false;\n"
        "\tbool ready = false;\n"
        "\tfor (struct dirent* de = readdir(d); de != nullptr; de = readdir(d)) {\n"
        "\t\tif (!android::base::StartsWith(de->d_name, \"input\"))\n"
        "\t\t\tcontinue;\n"
        "\t\tstd::string abs_caps;\n"
        "\t\tif (!android::base::ReadFileToString(\n"
        "\t\t        std::string(\"/sys/class/input/\") + de->d_name + \"/capabilities/abs\", &abs_caps))\n"
        "\t\t\tcontinue;\n"
        "\t\tabs_caps = android::base::Trim(abs_caps);\n"
        "\t\tconst size_t sp = abs_caps.find_last_of(' ');\n"
        "\t\tconst std::string low_word = (sp == std::string::npos) ? abs_caps : abs_caps.substr(sp + 1);\n"
        "\t\tif (low_word.empty())\n"
        "\t\t\tcontinue;\n"
        "\t\tconst unsigned long long mask = strtoull(low_word.c_str(), nullptr, 16);\n"
        "\t\tif ((mask & (1ULL << 53)) != 0) {\n"
        "\t\t\tready = true;\n"
        "\t\t\tbreak;\n"
        "\t\t}\n"
        "\t}\n"
        "\tclosedir(d);\n"
        "\treturn ready;\n"
        "}\n\n"
        "static bool Touch_Driver_Probed() {\n"
        "\treturn TWFunc::Path_Exists(\"/sys/devices/platform/goodix_ts.0\") ||\n"
        "\t       TWFunc::Path_Exists(\"/proc/goodix_ts\");\n"
        "}\n\n"
        "static bool Is_Touch_Module_Name(const std::string& name) {\n"
        "\tstd::string s = name;\n"
        "\tstd::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return std::tolower(c); });\n"
        "\tif (s.find(\"3626\") != std::string::npos || s.find(\"_fp\") != std::string::npos ||\n"
        "\t    s.find(\"fod\") != std::string::npos || s.find(\"health\") != std::string::npos)\n"
        "\t\treturn false;\n"
        "\tif (s == \"xiaomi_touch\" || s.find(\"goodix\") != std::string::npos ||\n"
        "\t    s.find(\"focaltech\") != std::string::npos || s.find(\"fts_touch\") != std::string::npos ||\n"
        "\t    s.find(\"oplus_bsp_tp\") != std::string::npos || s.find(\"gt99\") != std::string::npos ||\n"
        "\t    s.find(\"9916\") != std::string::npos || s.find(\"berlin\") != std::string::npos)\n"
        "\t\treturn true;\n"
        "\tif (s.find(\"touch\") != std::string::npos) {\n"
        "\t\tif (s.find(\"usb\") != std::string::npos || s.find(\"ps2\") != std::string::npos ||\n"
        "\t\t    s.find(\"dummy\") != std::string::npos || s.find(\"hid\") != std::string::npos ||\n"
        "\t\t    s.find(\"key\") != std::string::npos || s.find(\"audio\") != std::string::npos)\n"
        "\t\t\treturn false;\n"
        "\t\treturn true;\n"
        "\t}\n"
        "\treturn false;\n"
        "}\n\n"
        "// Loads the ROM's recovery module list and TW_LOAD_VENDOR_MODULES from the\n"
        "// ROM's own module directories. Order, dependencies and blocklist are the ROM's.\n"
        "static int Load_Rom_Modules(const std::string& kernel_release) {\n",
        "Touch_Input_Ready()",
    )

    replace_unique(
        kml,
        "\t// Names that are loaded, or are on the list already\n"
        "\tstd::unordered_set<std::string> seen;\n"
        "\tstd::vector<std::string> loaded;\n"
        "\tTWFunc::read_file(\"/proc/modules\", loaded);\n"
        "\tfor (const auto& line : loaded)\n"
        "\t\tseen.insert(Canonical_Module_Name(line));\n"
        "\tstd::string load_list;\n"
        "\tfor (const auto& line : wanted) {\n"
        "\t\tconst std::string name = Canonical_Module_Name(line);\n"
        "\t\tif (!name.empty() && name[0] != '#' && seen.insert(name).second)\n"
        "\t\t\tload_list += name + \"\\n\";\n"
        "\t}\n"
        "\tif (load_list.empty()) {\n"
        "\t\tLOGINFO(\"Requested modules are loaded\\n\");\n"
        "\t\treturn kernel_modules_requested.size();\n"
        "\t}\n\n"
        "\t// The ramdisk directories come last: they resolve dependencies that\n"
        "\t// first-stage init loaded from vendor_boot.\n"
        "\tstd::vector<std::string> paths;\n"
        "\tfor (const std::string& dir : {std::string(VENDOR_DLKM_MODULE_DIR), std::string(SYSTEM_DLKM_MODULE_DIR),\n"
        "\t                               release_dir, base_dir}) {\n"
        "\t\tif (TWFunc::Path_Exists(dir + \"/modules.dep\") &&\n"
        "\t\t    std::find(paths.begin(), paths.end(), dir) == paths.end())\n"
        "\t\t\tpaths.push_back(dir);\n"
        "\t}\n"
        "\tif (paths.empty())\n"
        "\t\treturn 0;\n\n"
        "\tconst std::string list_dir = \"/tmp/fox_rom_modules\";\n"
        "\tTWFunc::Recursive_Mkdir(list_dir);\n"
        "\tTWFunc::write_to_file(list_dir + \"/modules.load.twrp\", load_list);\n"
        "\tpaths.push_back(list_dir);\n\n"
        "\tconst bool had_display = Display_Device_Ready();\n"
        "\tModprobe m(paths, \"modules.load.twrp\", true);\n"
        "\tm.LoadListedModules(false);\n"
        "\tconst int modules_loaded = m.GetModuleCount();\n"
        "\tLOGINFO(\"Loaded %d modules from the ROM's module directories\\n\", modules_loaded);\n\n"
        "\t// The display driver can be one of them. Give ueventd and the DRM\n"
        "\t// connector a short time before the GUI starts.\n"
        "\tfor (int i = 0; modules_loaded > 0 && !had_display && i < 160 && !Display_Device_Ready(); ++i)\n"
        "\t\tusleep(25000);\n"
        "\treturn modules_loaded;\n",
        "\t// libmodprobe overwrites module_deps_ on duplicate module names, so the LAST\n"
        "\t// directory in paths wins: vendor_boot < system_dlkm < vendor < vendor_dlkm.\n"
        "\tstd::vector<std::string> paths;\n"
        "\tauto add_module_dir = [&](const std::string& dir) {\n"
        "\t\tif (TWFunc::Path_Exists(dir + \"/modules.dep\") &&\n"
        "\t\t    std::find(paths.begin(), paths.end(), dir) == paths.end())\n"
        "\t\t\tpaths.push_back(dir);\n"
        "\t};\n"
        "\tadd_module_dir(base_dir);\n"
        "\tadd_module_dir(release_dir);\n"
        "\tfor (const std::string& root : {std::string(SYSTEM_DLKM_MODULE_DIR), std::string(VENDOR_MODULE_DIR),\n"
        "\t                                std::string(VENDOR_DLKM_MODULE_DIR)}) {\n"
        "\t\tDIR* rd = opendir(root.c_str());\n"
        "\t\tif (rd) {\n"
        "\t\t\tfor (struct dirent* de = readdir(rd); de != nullptr; de = readdir(rd)) {\n"
        "\t\t\t\tif (de->d_name[0] == '.' || (de->d_type != DT_DIR && de->d_type != DT_UNKNOWN))\n"
        "\t\t\t\t\tcontinue;\n"
        "\t\t\t\tadd_module_dir(root + \"/\" + de->d_name);\n"
        "\t\t\t}\n"
        "\t\t\tclosedir(rd);\n"
        "\t\t}\n"
        "\t\tadd_module_dir(root);\n"
        "\t\tif (!kernel_release.empty())\n"
        "\t\t\tadd_module_dir(root + \"/\" + kernel_release);\n"
        "\t}\n"
        "\tif (paths.empty())\n"
        "\t\treturn 0;\n\n"
        "\t// Auto-discover any touch driver modules shipped by ported ROMs.\n"
        "\tfor (const auto& dir : paths) {\n"
        "\t\tDIR* md = opendir(dir.c_str());\n"
        "\t\tif (!md)\n"
        "\t\t\tcontinue;\n"
        "\t\tfor (struct dirent* de = readdir(md); de != nullptr; de = readdir(md)) {\n"
        "\t\t\tconst std::string fname(de->d_name);\n"
        "\t\t\tif (!android::base::EndsWith(fname, \".ko\"))\n"
        "\t\t\t\tcontinue;\n"
        "\t\t\tconst std::string cname = Canonical_Module_Name(fname);\n"
        "\t\t\tif (Is_Touch_Module_Name(cname))\n"
        "\t\t\t\twanted.push_back(fname);\n"
        "\t\t}\n"
        "\t\tclosedir(md);\n"
        "\t}\n\n"
        "\t// Names that are loaded, or are on the list already\n"
        "\tstd::unordered_set<std::string> seen;\n"
        "\tstd::vector<std::string> loaded;\n"
        "\tTWFunc::read_file(\"/proc/modules\", loaded);\n"
        "\tfor (const auto& line : loaded)\n"
        "\t\tseen.insert(Canonical_Module_Name(line));\n"
        "\tstd::string load_list;\n"
        "\tstd::string deferred_touch_list;\n"
        "\tfor (const auto& line : wanted) {\n"
        "\t\tconst std::string name = Canonical_Module_Name(line);\n"
        "\t\tif (!name.empty() && name[0] != '#' && seen.insert(name).second) {\n"
        "\t\t\tif (Is_Touch_Module_Name(name) && name != \"xiaomi_touch\")\n"
        "\t\t\t\tdeferred_touch_list += name + \"\\n\";\n"
        "\t\t\telse\n"
        "\t\t\t\tload_list += name + \"\\n\";\n"
        "\t\t}\n"
        "\t}\n"
        "\tload_list += deferred_touch_list;\n"
        "\tif (load_list.empty()) {\n"
        "\t\tLOGINFO(\"Requested modules are loaded\\n\");\n"
        "\t\treturn kernel_modules_requested.size();\n"
        "\t}\n\n"
        "\tconst std::string list_dir = \"/tmp/fox_rom_modules\";\n"
        "\tTWFunc::Recursive_Mkdir(list_dir);\n"
        "\tTWFunc::write_to_file(list_dir + \"/modules.load.twrp\", load_list);\n"
        "\tpaths.push_back(list_dir);\n\n"
        "\tconst bool had_display = Display_Device_Ready();\n"
        "\tModprobe m(paths, \"modules.load.twrp\", true);\n"
        "\tm.LoadListedModules(false);\n"
        "\tconst int modules_loaded = m.GetModuleCount();\n"
        "\tLOGINFO(\"Loaded %d modules from the ROM's module directories\\n\", modules_loaded);\n\n"
        "\t// The display driver can be one of them. Give ueventd and the DRM\n"
        "\t// connector a short time before the GUI starts.\n"
        "\tfor (int i = 0; modules_loaded > 0 && !had_display && i < 160 && !Display_Device_Ready(); ++i)\n"
        "\t\tusleep(25000);\n"
        "\t// Allow async touch firmware loading to finish before /vendor unmounts.\n"
        "\t// Goodix GT9916R takes ~3.3s to finish firmware init after probing; wait\n"
        "\t// for it instead of triggering postrecoveryboot.sh unnecessarily.\n"
        "\tint max_touch_wait = 30;\n"
        "\tfor (int i = 0; modules_loaded > 0 && i < max_touch_wait && !Touch_Input_Ready(); ++i) {\n"
        "\t\tif (i == 29 && Touch_Driver_Probed())\n"
        "\t\t\tmax_touch_wait = 90;\n"
        "\t\tusleep(50000);\n"
        "\t}\n"
        "\tif (!Touch_Input_Ready() && TWFunc::Path_Exists(\"/system/bin/postrecoveryboot.sh\")) {\n"
        "\t\tLOGINFO(\"Touch input missing after module load; running early touch recovery\\n\");\n"
        "\t\tTWFunc::Exec_Cmd(\"/system/bin/postrecoveryboot.sh --touch-only\");\n"
        "\t}\n"
        "\treturn modules_loaded;\n",
        "Is_Touch_Module_Name(cname)",
    )

    # 7. Install custom maintainer avatar in Settings -> About
    avatar_src = pathlib.Path(__file__).resolve().parent / "maintainer.png"
    avatar_dst = rec / "gui/theme/portrait_hdpi/images/Default/About/maintainer.png"
    if not avatar_src.is_file():
        print(f"ERROR: {avatar_src} not found", file=sys.stderr)
        sys.exit(1)
    if not avatar_dst.parent.is_dir():
        print(f"ERROR: {avatar_dst.parent} not found", file=sys.stderr)
        sys.exit(1)
    avatar_bytes = avatar_src.read_bytes()
    if avatar_dst.is_file() and avatar_dst.read_bytes() == avatar_bytes:
        print(f"Already installed: {avatar_dst}")
    else:
        avatar_dst.write_bytes(avatar_bytes)
        print(f"Installed maintainer avatar: {avatar_dst}")

    # 8. Set OrangeFox brand Dark theme as default UI style
    dark_src = rec / "gui/theme/portrait_hdpi/themes/styles/Dark.xml"
    style_dst = rec / "gui/theme/portrait_hdpi/themes/style.xml"
    if not dark_src.is_file():
        print(f"ERROR: {dark_src} not found", file=sys.stderr)
        sys.exit(1)
    dark_bytes = dark_src.read_bytes()
    if style_dst.is_file() and style_dst.read_bytes() == dark_bytes:
        print(f"Already installed: {style_dst}")
    else:
        style_dst.write_bytes(dark_bytes)
        print(f"Installed default Dark theme: {style_dst}")


def patch_update_engine(build_dir: pathlib.Path) -> None:
    ue = build_dir / "system/update_engine/aosp"

    # 1. dynamic_partition_control_android.cc: snapshot creation control
    dpc = ue / "dynamic_partition_control_android.cc"
    replace_unique(
        dpc,
        'bool DynamicPartitionControlAndroid::UnmapAllPartitions() {\n'
        '  GetSnapshotManager()->UnmapAllSnapshots();\n',
        'bool DynamicPartitionControlAndroid::UnmapAllPartitions() {\n'
        '  if (ExpectMetadataMounted()) {\n'
        '    GetSnapshotManager()->UnmapAllSnapshots();\n'
        '  }\n',
        'if (ExpectMetadataMounted()) {\n    GetSnapshotManager()->UnmapAllSnapshots();',
    )

    replace_unique(
        dpc,
        'bool DynamicPartitionControlAndroid::PreparePartitionsForUpdate(\n',
        'static bool IsIncrementalUpdate(const DeltaArchiveManifest& manifest) {\n'
        '  const auto& partitions = manifest.partitions();\n'
        '  return std::any_of(partitions.begin(), partitions.end(), [](const auto& p) {\n'
        '    return p.has_old_partition_info();\n'
        '  });\n'
        '}\n\n'
        'bool DynamicPartitionControlAndroid::PreparePartitionsForUpdate(\n',
        'static bool IsIncrementalUpdate(',
    )

    replace_unique(
        dpc,
        '    if (target_supports_snapshot_) {\n'
        '      if (PrepareSnapshotPartitionsForUpdate(\n'
        '              source_slot, target_slot, manifest, required_size)) {\n'
        '        return true;\n'
        '      }\n',
        '    if (target_supports_snapshot_) {\n'
        '      if (!IsRecovery() ||\n'
        '          (IsRecovery() &&\n'
        '           (IsIncrementalUpdate(manifest) ||\n'
        '            android::base::GetProperty("ro.virtual_ab.skip_snapshot_creation", "") != "true"))) {\n'
        '        if (PrepareSnapshotPartitionsForUpdate(\n'
        '                source_slot, target_slot, manifest, required_size)) {\n'
        '          return true;\n'
        '        }\n'
        '      } else {\n'
        '        LOG(INFO) << "Skip snapshot creation..";\n'
        '        metadata_device_ = nullptr;\n'
        '      }\n',
        'ro.virtual_ab.skip_snapshot_creation',
    )

    replace_unique(
        dpc,
        '  return GetSnapshotManager()->MapAllSnapshots(kMapSnapshotTimeout);\n',
        '  return ExpectMetadataMounted() && GetSnapshotManager()->MapAllSnapshots(kMapSnapshotTimeout);\n',
        'ExpectMetadataMounted() && GetSnapshotManager()->MapAllSnapshots',
    )

    replace_unique(
        dpc,
        'bool DynamicPartitionControlAndroid::UpdateUsesSnapshotCompression() {\n'
        '  return GetVirtualAbFeatureFlag().IsEnabled() &&\n'
        '         GetSnapshotManager()->UpdateUsesCompression();\n}\n',
        'bool DynamicPartitionControlAndroid::UpdateUsesSnapshotCompression() {\n'
        '  return GetVirtualAbFeatureFlag().IsEnabled() && ExpectMetadataMounted() &&\n'
        '         GetSnapshotManager()->UpdateUsesCompression();\n}\n',
        'ExpectMetadataMounted() &&\n         GetSnapshotManager()->UpdateUsesCompression()',
    )

    # 2. cleanup_previous_update_action.cc: snapshot check control
    replace_unique(
        ue / "cleanup_previous_update_action.cc",
        '  if (metadata_device_ == nullptr) {\n'
        '    metadata_device_ = snapshot_->EnsureMetadataMounted();\n'
        '  }\n',
        '  if (metadata_device_ == nullptr) {\n'
        '    metadata_device_ = snapshot_->EnsureMetadataMounted();\n'
        '  }\n\n'
        '  if (kIsRecovery &&\n'
        '      android::base::GetProperty("ro.virtual_ab.skip_snapshot_check", "") == "true") {\n'
        '    LOG(INFO) << "Skip snapshot check..";\n'
        '    processor_->ActionComplete(this, ErrorCode::kSuccess);\n'
        '    return;\n'
        '  }\n',
        'ro.virtual_ab.skip_snapshot_check',
    )


def patch_vold(build_dir: pathlib.Path) -> None:
    vold = build_dir / "system/vold"

    # 1. Declare PersonalizedHashSP800Sha512 for Android 17 SyntheticPassword V4
    replace_unique(
        vold / "HashPassword.h",
        "std::string PersonalizedHashSP800(const char* label, const char* context, const char* key, const size_t key_size);\n",
        "std::string PersonalizedHashSP800(const char* label, const char* context, const char* key, const size_t key_size);\n"
        "std::string PersonalizedHashSP800Sha512(const char* label, const char* context, const char* key, const size_t key_size);\n",
        "PersonalizedHashSP800Sha512",
    )

    # 2. Implement PersonalizedHashSP800Sha512 (HMAC-SHA512 truncated to first 32 bytes / 64 hex chars)
    replace_unique(
        vold / "HashPassword.cpp",
        "std::string HashPassword(const std::string& Password) {\n",
        "std::string PersonalizedHashSP800Sha512(const char* label, const char* context, const char* key, const size_t key_size) {\n"
        "\tHMAC_CTX ctx;\n"
        "\tHMAC_CTX_init(&ctx);\n"
        "\tHMAC_Init_ex(&ctx, key, key_size, EVP_sha512(), NULL);\n"
        "\tunsigned int counter = 1;\n"
        "\tendianswap(&counter);\n"
        "\tHMAC_Update(&ctx, (const unsigned char*)&counter, 4);\n"
        "\tHMAC_Update(&ctx, (const unsigned char*)label, strlen(label));\n"
        "\tconst unsigned char divider = 0;\n"
        "\tHMAC_Update(&ctx, &divider, 1);\n"
        "\tHMAC_Update(&ctx, (const unsigned char*)context, strlen(context));\n"
        "\tunsigned int contextDisambiguation = strlen(context) * 8;\n"
        "\tendianswap(&contextDisambiguation);\n"
        "\tHMAC_Update(&ctx, (const unsigned char*)&contextDisambiguation, 4);\n"
        "\tunsigned int finalValue = 256;\n"
        "\tendianswap(&finalValue);\n"
        "\tHMAC_Update(&ctx, (const unsigned char*)&finalValue, 4);\n\n"
        "\tunsigned char output[SHA512_DIGEST_LENGTH];\n"
        "\tunsigned int out_size = 0;\n"
        "\tHMAC_Final(&ctx, output, &out_size);\n"
        "\tHMAC_CTX_cleanup(&ctx);\n\n"
        "\tint index = 0;\n"
        "\tchar hex_hash[SHA256_HEX_SIZE + 1];\n"
        "\tfor(index = 0; index < SHA256_DIGEST_LENGTH; index++)\n"
        '\t\tsprintf(hex_hash + (index * 2), "%02x", output[index]);\n'
        "\thex_hash[SHA256_HEX_SIZE] = 0;\n"
        "\tstd::string ret = hex_hash;\n"
        "\treturn ret;\n"
        "}\n\n"
        "std::string HashPassword(const std::string& Password) {\n",
        "PersonalizedHashSP800Sha512",
    )

    # 3. Support SYNTHETIC_PASSWORD_VERSION_V4 (4) in Decrypt.cpp
    decrypt = vold / "Decrypt.cpp"
    replace_unique(
        decrypt,
        "#define SYNTHETIC_PASSWORD_VERSION_V3 3\n",
        "#define SYNTHETIC_PASSWORD_VERSION_V3 3\n"
        "#define SYNTHETIC_PASSWORD_VERSION_V4 4\n",
        "SYNTHETIC_PASSWORD_VERSION_V4",
    )

    replace_unique(
        decrypt,
        "\t\tif (*byteptr != SYNTHETIC_PASSWORD_VERSION_V2 && *byteptr != SYNTHETIC_PASSWORD_VERSION_V1\n"
        "\t\t\t\t&& *byteptr != SYNTHETIC_PASSWORD_VERSION_V3) {\n",
        "\t\tif (*byteptr != SYNTHETIC_PASSWORD_VERSION_V2 && *byteptr != SYNTHETIC_PASSWORD_VERSION_V1\n"
        "\t\t\t\t&& *byteptr != SYNTHETIC_PASSWORD_VERSION_V3\n"
        "\t\t\t\t&& *byteptr != SYNTHETIC_PASSWORD_VERSION_V4) {\n",
        "&& *byteptr != SYNTHETIC_PASSWORD_VERSION_V4",
    )

    replace_unique(
        decrypt,
        "\t\tif (*synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V2\n"
        "\t\t\t\t|| *synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V3) {\n"
        '\t\t\tprintf("spblob v2 / v3\\n");\n',
        "\t\tif (*synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V2\n"
        "\t\t\t\t|| *synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V3\n"
        "\t\t\t\t|| *synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V4) {\n"
        '\t\t\tprintf("spblob v2 / v3 / v4\\n");\n',
        "|| *synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V4",
    )

    replace_unique(
        decrypt,
        "\t\t\tif (*synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V3) {\n"
        "\t\t\t\t// V3 uses SP800 instead of SHA512\n"
        "\t\t\t\tdisk_decryption_secret_key = PersonalizedHashSP800(PERSONALIZATION_FBE_KEY, PERSONALISATION_CONTEXT, (const char*)secret_key, secret_key_real_size);\n"
        "\t\t\t} else {\n"
        "\t\t\t\tdisk_decryption_secret_key = PersonalizedHash(PERSONALIZATION_FBE_KEY, (const char*)secret_key, secret_key_real_size);\n"
        "\t\t\t}\n",
        "\t\t\tif (*synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V4) {\n"
        "\t\t\t\t// V4 uses SP800-108 with HMAC-SHA512 truncated to 256 bits\n"
        "\t\t\t\tdisk_decryption_secret_key = PersonalizedHashSP800Sha512(PERSONALIZATION_FBE_KEY, PERSONALISATION_CONTEXT, (const char*)secret_key, secret_key_real_size);\n"
        "\t\t\t} else if (*synthetic_password_version == SYNTHETIC_PASSWORD_VERSION_V3) {\n"
        "\t\t\t\t// V3 uses SP800 instead of SHA512\n"
        "\t\t\t\tdisk_decryption_secret_key = PersonalizedHashSP800(PERSONALIZATION_FBE_KEY, PERSONALISATION_CONTEXT, (const char*)secret_key, secret_key_real_size);\n"
        "\t\t\t} else {\n"
        "\t\t\t\tdisk_decryption_secret_key = PersonalizedHash(PERSONALIZATION_FBE_KEY, (const char*)secret_key, secret_key_real_size);\n"
        "\t\t\t}\n",
        "PersonalizedHashSP800Sha512(",
    )


def main() -> None:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <BUILD_DIR>", file=sys.stderr)
        sys.exit(2)

    build_dir = pathlib.Path(sys.argv[1]).resolve()
    patch_soong(build_dir)
    patch_recovery(build_dir)
    patch_update_engine(build_dir)
    patch_vold(build_dir)


if __name__ == "__main__":
    main()

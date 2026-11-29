//
// SPDX-FileCopyrightText: The OrangeFox Recovery Project
// SPDX-License-Identifier: GPL-3.0-or-later
//

#include <sys/mount.h>

#include <android-base/logging.h>
#include <fstab/fstab.h>

#include "partitions.hpp"

namespace {

constexpr char kInternalStorage[] = "/sdcard";

class MarblePartition final : public BasePartition {
  public:
    bool PreWipeEncryption() override {
        android::fs_mgr::Fstab mounts;
        if (!android::fs_mgr::ReadFstabFromFile("/proc/mounts", &mounts)) {
            LOG(ERROR) << "Could not read mounts before formatting data";
            return false;
        }
        if (!android::fs_mgr::GetEntryForMountPoint(&mounts, kInternalStorage)) {
            return true;
        }

        PartitionManager.Remove_MTP_Storage("/data");
        // A recovery process restart can leave multiple binds at this path.
        for (const auto& mount : mounts) {
            if (mount.mount_point == kInternalStorage && umount2(kInternalStorage, 0) < 0) {
                PLOG(ERROR) << "Could not unmount " << kInternalStorage << " before formatting data";
                return false;
            }
        }

        mounts.clear();
        if (!android::fs_mgr::ReadFstabFromFile("/proc/mounts", &mounts) ||
            android::fs_mgr::GetEntryForMountPoint(&mounts, kInternalStorage)) {
            LOG(ERROR) << "Could not confirm " << kInternalStorage << " is unmounted";
            return false;
        }
        return true;
    }
};

}  // namespace

BasePartition* make_partition() {
    return new MarblePartition();
}

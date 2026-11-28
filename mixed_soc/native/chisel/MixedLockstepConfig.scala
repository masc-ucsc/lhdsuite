package chipyard

import org.chipsalliance.cde.config.Config
import freechips.rocketchip.devices.tilelink.BootROMLocated
import freechips.rocketchip.util.SystemFileName

// Simulation firmware compiled using the common RV32/RV64 instruction subset.
class MixedLockstepConfig extends Config(new Config((site, here, up) => {
  case BootROMLocated(location) => up(BootROMLocated(location), site).map(_.copy(
    contentFileName = SystemFileName(sys.env("MIXED_SOC_BOOTROM"))))
}) ++ new MixedRocketBoomV4Config)

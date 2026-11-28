package chipyard

import constellation.channel._
import constellation.noc.NoCParams
import constellation.protocol.{DiplomaticNetworkNodeMapping, SimpleTLNoCParams}
import constellation.routing._
import constellation.soc.WithSbusNoC
import constellation.topology.{Mesh2D, TerminalRouter}
import scala.collection.immutable.ListMap
import org.chipsalliance.cde.config.Config

private object MixedMesh {
  // Match complete core numbers (the next character is a space in the
  // ICache/DCache client name). Core 1 must not also match Core 10.
  val clients = ListMap.from((0 until 16).map(i => s"Core $i " -> i)) +
    ("serial_tl" -> 17) + ("stream-reader" -> 16)
  val params = SimpleTLNoCParams(
    DiplomaticNetworkNodeMapping(clients, ListMap("system[0]" -> 16, "pbus" -> 17)),
    NoCParams(
      topology = TerminalRouter(Mesh2D(6, 3)),
      channelParamGen = (_, _) => UserChannelParams(Seq.fill(5)(UserVirtualChannelParams(4))),
      routingRelation = BlockingVirtualSubnetworksRouting(
        TerminalRouterRouting(Mesh2DDimensionOrderedRouting()), 5, 1)))
}

// IDs are allocated from the rightmost tile fragment upward.
class MixedRocketBoomV4Config extends Config(
  new WithSbusNoC(MixedMesh.params) ++
  new chipyard.config.WithMultiRoCC ++
  new chipyard.config.WithMultiRoCCFromBuildRoCC(12) ++
  new gemmini.DefaultGemminiConfig ++
  new boom.v4.common.WithNLargeBooms(1) ++
  new boom.v4.common.WithNGigaBooms(1) ++
  new boom.v4.common.WithNMediumBooms(1) ++
  new boom.v4.common.WithNSmallBooms(1) ++
  new freechips.rocketchip.rocket.WithL1DCacheWays(2) ++
  new freechips.rocketchip.rocket.WithRV32 ++
  new freechips.rocketchip.rocket.WithNSmallCores(12) ++
  new chipyard.config.WithSystemBusWidth(128) ++
  new chipyard.config.AbstractConfig)

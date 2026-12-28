# 593. Devices are told the port that listens

Release: v0.34.0

- **Context**: the first screen of a new appliance told every device to send to port 162 at the console's address. The
  installer offers another port (`--trap-port 1162`), and on Kubernetes traps enter by a Service whose address is not
  the console's: whoever followed the screen got silence, on the one step that has to work. The commands for an SNMPv3
  user said 162 too, even inside a broker with its own port or behind a proxy.
- **Decision**: one function says where to send (`core/brokers.js`, `trapTarget`), and every screen that says it asks
  there. The port is the one the appliance listens on, or the broker's own; a proxied broker's devices send to its
  proxy. `GET /api/brokers` already carried `trap_port`.
- **On Kubernetes** the screen gives the command that prints the Service's address, found by the chart's own label. The
  appliance does not look it up: its role may read its own pods and nothing else (#542), and a Service is not worth
  widening that for.
- **The picture in Availability** counts the brokers a trap has come from, and says *no trap yet* before the first.
- **Trade-off**: `docker run -p 162:1162` maps a port the appliance cannot see, and is told 1162. The Compose file maps
  the same number on both sides.

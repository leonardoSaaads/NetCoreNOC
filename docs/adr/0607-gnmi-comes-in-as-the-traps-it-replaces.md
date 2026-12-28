# 607. gNMI comes in as the traps it replaces

Release: v0.34.0

- **Context**: newer equipment streams its state over gNMI, and some of it sends no trap. A gNMI client in here means
  gRPC, protobuf, a certificate for each device and a model for each vendor.
- **Decision**: none of it is built. [gNMIc](https://gnmic.openconfig.net), OpenConfig's own collector, runs beside the
  devices and writes SNMP traps from what they stream; the broker reads them as it reads any other. The appliance
  serves the file that does it, `/proxy/gnmic.yaml`, and the broker's page has the steps. The collector asks the broker
  for its devices and their access (#612).
- **A port and a BGP session become the same alarms as the device's own traps** (`linkDown`, `bgpBackwardTransition`),
  so a device that sends both raises one alarm. The device is the address in the trap's own field, taken only from a
  collector listed under *Trap forwarders*.
- **Trade-off**: the collector is the customer's to run, and only what the file maps becomes an alarm. Measured with
  gNMIc 31d3bbd against a simulated gNMI target; no real device was at hand.

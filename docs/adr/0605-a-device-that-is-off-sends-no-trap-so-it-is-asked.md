# 605. A device that is off sends no trap, so it is asked

Release: v0.34.0

- **Context**: every alarm here began with something a device said. One without power, or with its management path
  cut, says nothing, and the console showed it as quiet: the worst fault looked like none.
- **Decision**: each element is asked every minute whether it is there (`ingest/wire/echo.py`, `engine/watch/`): an ICMP
  echo, and where that has no answer a TCP connection to 22, 443, 23 or 80, where **a refusal is an answer too**. The
  silence is an ordinary alarm: maintenance, correlation, the case and its clear are those of a trap.
- **Three rules keep it from flooding a control room**: only an element that has answered can fall silent; it takes
  three turns in a row; and when nobody answers at once it takes twice as many, since the way there is then the
  likelier fault. Zabbix and OpenNMS came to the same two after years of false storms (proxy unreachable, path outage).
- **Behind a remote proxy, the proxy asks.** A silence seen from the wrong side of a firewall is a false one. A proxy
  that stops calling judges nothing.
- **On from the start**, for each broker, and switched off there or for one element. It sends the question and nothing
  else: no credential, no payload.
- **Trade-off**: the appliance now originates traffic to the managed network, which it did not
  ([`security.md`](../security.md)). An element that answers neither way is known by its traps alone, and says so.

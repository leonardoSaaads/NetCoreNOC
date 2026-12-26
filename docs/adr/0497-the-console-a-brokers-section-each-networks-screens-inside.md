# 497. The console: a Brokers section, each network's screens inside it

Release: v0.31.0

- **Decision** (`registry.js`, `sidebar.js`, `brokers.js`): the Broker plane's sidebar is
  *Operations* (Overview, Situations, Trap catalogue, Maintenance), **Brokers** (All brokers, then
  each broker; under the open one its Network graph, Timeline, Entities, Maintenance and Learning)
  and *Administer*. Network graph, Timeline, Entities, Learning and the Judge exist only inside a
  broker; *Evidence* is gone with them.
- **Decision** (`views/brokers.js`, `parts/brokerwizard.js`, `brokerhome.js`): *All brokers* lists
  each like Zabbix's proxies — how its traps arrive, whether they are arriving (listening, its
  proxy's last batch, or why not), elements, live situations, last trap. Adding one is three steps:
  how its traps arrive (own port + ranges preselected), its network, review; a proxy's token and the
  command that starts the proxy are shown once. A broker's page says how to send it traps, holds an
  admin's changes, and leads to its five screens.
- **Decision** (`views/parts/brokerpick.js`, `heading.js`): the Overview has **All brokers / one
  broker** at its heading's right, in the address (`?broker=`); Situations has the same filter and
  names each situation's broker. The live stream follows the broker of the address
  (`brokers.brokerOfRoute`), and an answer for a broker no longer chosen is dropped.
- **Decision** (`parts/brokerlearn.js`): a broker's Learning is four tabs — To judge, Models (its
  decider and pin), Judge, Site training. Settings offers Models and Site training only while one
  network is monitored; the old addresses (`#/graph`, `#/promotion`, …) open the screen inside the
  broker of what they name, and with one network show it as it always was.
- **Decision**: People & access → Visibility shows `broker:<id>` in its examples and lists each
  broker's id.
- **Reason**: the owner's request (2026-11-22), with Grafana's dashboard variable and Zabbix's
  proxy list as the patterns: a network is a place you go into, not a filter you remember to set.

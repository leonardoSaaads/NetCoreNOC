# 598. A routine knows where the alarm is

Release: v0.34.0

- **Context**: a trap says *interface 27*, or *entity 1040*. A command wants `0/0/0/1`. A routine could only be
  written for one port of one device, which is not a routine.
- **Decision**: beside `{ip}` and `{entity}`, a routine has `{port}` (`0/0/0/1`), `{interface}` (`Optics0/0/0/1`) and
  `{index}` (the `ifIndex`). They come from what the trap carried, then from the names the element's other alarms
  gave its ports.
- **A name of the routine's own wins**: an input or a saved value called `port` stays what it was.
- **The severity is the Broker's**: a routine that runs on *critical* looks at the worst alarm of the situation, which
  is what the screen shows, and not only at the first.
- **Only what is plain goes into a command**, as before (#463): a name with a space or a quote is refused.
- **Trade-off**: a device that sends an index and never a name leaves `{port}` empty, and the routine goes to the NOC
  queue saying so rather than asking about the wrong port.

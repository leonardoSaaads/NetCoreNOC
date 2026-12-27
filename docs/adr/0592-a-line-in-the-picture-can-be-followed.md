# 592. A line in the picture can be followed

Release: v0.34.0

- **Context**: *Where it runs* (#556) drew a curve from each box to each other. With three appliance pods and three
  databases the curves crossed, lay on each other and met at one arrowhead, and nobody could tell which was which.
- **Decision**: lines go by right angles, in the free space between two columns. Lines of one kind from one box are
  one trunk that branches; every other line has its own lane and its own point of arrival, and its kind
  (*writes*, *streams*) is a word in the lane, once. Between boxes that stand level the line is straight.
- **The lines are for the eye**: each box is a button that says in words what it is and how it is, and opens its
  details, so nothing is only in a line or a colour.
- **Reason**: orthogonal routing with separate ports is what wiring and deployment diagrams use, and it can be tested:
  no segment through a box, no two lines on each other, arrivals at least 10 px apart
  (`tests/ui/test_topology_lines.py`).
- **No library**: the picture is at most a dozen boxes in fixed columns. `availroutes.js` is arithmetic on rectangles
  the browser has already laid out, about 100 lines, and a layout engine would be a dependency to ship and pin.
- **Devices behind one address**: the note that traps arrive from a container's gateway is drawn too — devices, the
  gateway, the appliance — with the way out beside it, in place of a paragraph.
- **Trade-off**: the columns are fixed: what sends, the appliance, its databases, the backups. A deployment with
  another shape would need another column, not another algorithm.

# 366. An organization is attribution, and the schema says it is not isolation

Release: v0.21.0

- **D1**: the appliance may monitor two, three or four providers; every element belongs to one,
  every window belongs to one, every list filters by it.
- **II.4 asked for the line to be drawn, so it is drawn in the migration itself**, in a banner:
  *"⚠ THIS IS NOT TENANT ISOLATION, AND NOTHING BELOW MAKES IT ONE."* Correlation still learns
  across every network element; a situation may still form across an organization boundary; no read
  path denies on the column. It is a label answering *"whose equipment is this?"*.
- **Why say it that loudly.** `crosscutting/shaping/scope.py` has carried the same warning about
  visibility scoping since v0.7.0 and it was still being misread four years later. A column named
  `organization_id` **looks** like a tenant key; the failure mode is an operator who believes two
  providers' data cannot mix and finds out from a customer that it did. Claiming isolation this
  schema does not provide would be worse than not having the column at all.
- **`device` deliberately does not gain the column.** A device belongs to whatever NE reports it;
  a second, independently-writable answer to the same question is a second answer that can disagree.

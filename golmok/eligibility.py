"""Shared receipt eligibility fragment for model-free recommendations.

Keep the equivalent fragment in the portable query files and browser SHORTEST example.
The snapshot is immutable; only the latest receipt on/before the question date affects eligibility.
"""

EXCLUDED_EVENTS = """
COLLECT {
  MATCH (cv:Verification)-[:VERIFIES]->(fact:Event)
  WHERE cv.checkedOn <= day
  WITH fact, cv ORDER BY cv.checkedAt DESC, cv.id DESC
  WITH fact, collect(cv)[0] AS latest
  WHERE latest.outcome IN ['changed', 'unreachable']
  RETURN fact.id LIMIT 10000
}
""".strip()

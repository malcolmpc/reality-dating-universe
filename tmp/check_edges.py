cat <<'EOF' > /tmp/check_edges.py
import sqlite3
from pathlib import Path

conn = sqlite3.connect(Path("data/love_island/love_island.sqlite"))
cur = conn.cursor()

print("By franchise, season, relationship_type, source_name:")
for row in cur.execute("""
    SELECT franchise, season, relationship_type, source_name, COUNT(*)
    FROM relationship_edges
    GROUP BY franchise, season, relationship_type, source_name
    ORDER BY franchise, season, relationship_type
"""):
    print(" ", row)

print("\nAny single-token or suspicious person_ids:")
for row in cur.execute("""
    SELECT DISTINCT person_a_id, person_a_raw, franchise, season
    FROM relationship_edges
    WHERE person_a_id NOT LIKE '%-%' OR LENGTH(person_a_id) < 3
    UNION
    SELECT DISTINCT person_b_id, person_b_raw, franchise, season
    FROM relationship_edges
    WHERE person_b_id NOT LIKE '%-%' OR LENGTH(person_b_id) < 3
    ORDER BY franchise, season, person_a_id
"""):
    print(" ", row)

conn.close()
EOF
python3 /tmp/check_edges.py
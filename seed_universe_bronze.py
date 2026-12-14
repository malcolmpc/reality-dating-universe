from datetime import datetime, timezone
import json
from pathlib import Path

BRONZE_DIR = Path("data/universe")

PERFECT_MATCH_CAST = [
    # Season 1
    {"season": 1, "full_name": "Dom Gabriel", "age": 30, "origin_show": "The Mole", "origin_season": 6, "status": "Winner"},
    {"season": 1, "full_name": "Georgia Hassarati", "age": 26, "origin_show": "Too Hot to Handle", "origin_season": 3, "status": "Winner"},
    {"season": 1, "full_name": "Bartise Bowden", "age": 27, "origin_show": "Love Is Blind", "origin_season": 3, "status": "Finalist"},
    {"season": 1, "full_name": "Chloe Veitch", "age": 24, "origin_show": "Too Hot to Handle", "origin_season": 1, "status": "Finalist"},
    {"season": 1, "full_name": "Izzy Fairthorne", "age": 22, "origin_show": "Too Hot to Handle", "origin_season": 3, "status": "Finalist"},
    {"season": 1, "full_name": "Joey Sasso", "age": 29, "origin_show": "The Circle", "origin_season": 1, "status": "Finalist"},
    {"season": 1, "full_name": "Kariselle Snow", "age": 27, "origin_show": "Sexy Beasts", "origin_season": 1, "status": "Finalist"},
    {"season": 1, "full_name": "Lauren Chamblin", "short_name": "LC", "age": 31, "origin_show": "Love Is Blind", "origin_season": 1, "status": "Finalist"},
    {"season": 1, "full_name": "Nick Uhlenhuth", "age": 29, "origin_show": "The Circle", "origin_season": 3, "status": "Finalist"},
    {"season": 1, "full_name": "Shayne Jansen", "age": 33, "origin_show": "Love Is Blind", "origin_season": 2, "status": "Finalist"},
    {"season": 1, "full_name": "Abbey Humphreys", "age": 27, "origin_show": "Twentysomethings: Austin", "origin_season": 1, "status": "Eliminated"},
    {"season": 1, "full_name": "Damian Powers", "age": 31, "origin_show": "Love Is Blind", "origin_season": 1, "status": "Eliminated"},
    {"season": 1, "full_name": "Francesca Farago", "age": 30, "origin_show": "Too Hot to Handle", "origin_season": 1, "status": "Eliminated"},
    {"season": 1, "full_name": "Diamond Jack", "age": 31, "origin_show": "Love Is Blind", "origin_season": 1, "status": "Eliminated"},
    {"season": 1, "full_name": "Ines Tazi", "age": 26, "origin_show": "The Circle France", "origin_season": 1, "status": "Eliminated"},
    {"season": 1, "full_name": "Mitchell Eason", "age": 23, "origin_show": "The Circle", "origin_season": 2, "status": "Eliminated"},
    {"season": 1, "full_name": "Will Richardson", "age": 30, "origin_show": "The Mole", "origin_season": 6, "status": "Eliminated"},
    {"season": 1, "full_name": "Colony Reeves", "age": 31, "origin_show": "Selling Tampa", "origin_season": 1, "status": "Eliminated"},
    {"season": 1, "full_name": "Chase DeMoor", "age": 26, "origin_show": "Too Hot to Handle", "origin_season": 2, "status": "Eliminated"},
    {"season": 1, "full_name": "Savannah Palacio", "age": 26, "origin_show": "The Circle", "origin_season": 2, "status": "Eliminated"},
    {"season": 1, "full_name": "Anne-Sophie Petit-Frere", "age": 28, "origin_show": "Selling Tampa", "origin_season": 1, "status": "Eliminated"},
    {"season": 1, "full_name": "Calvin Crooks", "age": 32, "origin_show": "The Circle", "origin_season": 3, "status": "Eliminated"},
    {"season": 1, "full_name": "Zay Wilson", "age": 27, "origin_show": "The Ultimatum: Marry or Move On", "origin_season": 1, "status": "Eliminated"},
    # Season 2
    {"season": 2, "full_name": "Christine Obanor", "age": 27, "origin_show": "Too Hot to Handle", "origin_season": 5, "status": "Winner"},
    {"season": 2, "full_name": "Nigel Jones", "age": 30, "origin_show": "Too Hot to Handle", "origin_season": 4, "status": "Winner"},
    {"season": 2, "full_name": "Alara Taneri", "age": 24, "origin_show": "Dated and Related", "origin_season": 1, "status": "Finalist"},
    {"season": 2, "full_name": "Bryton Constantin", "age": 23, "origin_show": "Squid Game: The Challenge", "origin_season": 1, "status": "Finalist"},
    {"season": 2, "full_name": "Chris Hahn", "age": 28, "origin_show": "Dated and Related", "origin_season": 1, "status": "Finalist"},
    {"season": 2, "full_name": "Elys Hutchinson", "age": 24, "origin_show": "Too Hot to Handle", "origin_season": 5, "status": "Finalist"},
    {"season": 2, "full_name": "Kaz Bishop", "age": 31, "origin_show": "Dated and Related", "origin_season": 1, "status": "Finalist"},
    {"season": 2, "full_name": "Micah Lussier", "age": 28, "origin_show": "Love Is Blind", "origin_season": 4, "status": "Finalist"},
    {"season": 2, "full_name": "Stevan Ditter", "age": 29, "origin_show": "Too Hot to Handle", "origin_season": 3, "status": "Finalist"},
    {"season": 2, "full_name": "Tolu Ekundare", "age": 26, "origin_show": "The Trust: A Game of Greed", "origin_season": 1, "status": "Finalist"},
    {"season": 2, "full_name": "Izzy Zapata", "age": 32, "origin_show": "Love Is Blind", "origin_season": 5, "status": "Eliminated"},
    {"season": 2, "full_name": "Jessica Vestal", "age": 29, "origin_show": "Love Is Blind", "origin_season": 6, "status": "Eliminated"},
    {"season": 2, "full_name": "Harry Jowsey", "age": 27, "origin_show": "Too Hot to Handle", "origin_season": 1, "status": "Eliminated"},
    {"season": 2, "full_name": "Justin Assada", "age": 26, "origin_show": "Surviving Paradise", "origin_season": 1, "status": "Eliminated"},
    {"season": 2, "full_name": "Brittan Byrd", "age": 23, "origin_show": "Too Hot to Handle", "origin_season": 4, "status": "Eliminated"},
    {"season": 2, "full_name": "Holly Scarfone", "age": 25, "origin_show": "Too Hot to Handle", "origin_season": 3, "status": "Eliminated"},
    {"season": 2, "full_name": "Melinda Melrose", "age": 31, "origin_show": "Too Hot to Handle", "origin_season": 2, "status": "Eliminated"},
    {"season": 2, "full_name": "Dom Gabriel", "age": 29, "origin_show": "The Mole", "origin_season": 6, "status": "Eliminated"},
    {"season": 2, "full_name": "Jake Cunningham", "age": 29, "origin_show": "The Ultimatum: Marry or Move On", "origin_season": 1, "status": "Eliminated"},
    {"season": 2, "full_name": "Dominique Defoe", "age": 24, "origin_show": "Too Hot to Handle", "origin_season": 4, "status": "Eliminated"},
    {"season": 2, "full_name": "Xanthi Perdikomatis", "age": 25, "origin_show": "The Circle", "origin_season": 5, "status": "Eliminated"},
    {"season": 2, "full_name": "Trevor Sova", "age": 31, "origin_show": "Love Is Blind", "origin_season": 6, "status": "Unplaced"},
    # Season 3
    {"season": 3, "full_name": "Daniel Perfetto", "age": 28, "origin_show": "Dated and Related", "origin_season": 1, "status": "Winner"},
    {"season": 3, "full_name": "Lucy Syed", "age": 29, "origin_show": "Too Hot to Handle", "origin_season": 6, "status": "Winner"},
    {"season": 3, "full_name": "Amber Desiree Smith", "short_name": "AD", "age": 34, "origin_show": "Love Is Blind", "origin_season": 6, "status": "Runner-up"},
    {"season": 3, "full_name": "Ollie Sutherland", "age": 33, "origin_show": "Love Is Blind: UK", "origin_season": 1, "status": "Runner-up"},
    {"season": 3, "full_name": "Freddie Powell", "age": 33, "origin_show": "Love Is Blind: UK", "origin_season": 1, "status": "Finalist"},
    {"season": 3, "full_name": "Louis Russell", "age": 24, "origin_show": "Too Hot to Handle", "origin_season": 5, "status": "Finalist"},
    {"season": 3, "full_name": "Madison Errichiello", "age": 28, "origin_show": "Love Is Blind", "origin_season": 8, "status": "Finalist"},
    {"season": 3, "full_name": "Rachel Recchia", "age": 29, "origin_show": "The Bachelor", "origin_season": 26, "status": "Finalist"},
    {"season": 3, "full_name": "Ray Gantt", "age": 29, "origin_show": "Love Island USA", "origin_season": 1, "status": "Finalist"},
    {"season": 3, "full_name": "Sandy Gallagher", "age": 27, "origin_show": "The Ultimatum: Marry or Move On", "origin_season": 3, "status": "Finalist"},
    {"season": 3, "full_name": "Carrington Rodriguez", "age": 27, "origin_show": "Love Island USA", "origin_season": 2, "status": "Eliminated"},
    {"season": 3, "full_name": "JR Warren", "age": 33, "origin_show": "The Ultimatum: Marry or Move On", "origin_season": 3, "status": "Eliminated"},
    {"season": 3, "full_name": "Juliette Porter", "age": 27, "origin_show": "Siesta Key", "origin_season": 1, "status": "Eliminated"},
    {"season": 3, "full_name": "Scott van-der-Sluis", "age": 24, "origin_show": "Love Island UK", "origin_season": 10, "status": "Eliminated"},
    {"season": 3, "full_name": "Jalen Olomu-Brown", "age": 27, "origin_show": "Too Hot to Handle", "origin_season": 6, "status": "Eliminated"},
    {"season": 3, "full_name": "Justine Joy Ndiba", "short_name": "Justine", "age": 32, "origin_show": "Love Island USA", "origin_season": 2, "status": "Eliminated"},
    {"season": 3, "full_name": "Olivia Rae", "age": 27, "origin_show": "Temptation Island", "origin_season": 9, "status": "Eliminated"},
    {"season": 3, "full_name": "Clayton Echard", "age": 32, "origin_show": "The Bachelorette", "origin_season": 18, "status": "Eliminated"},
    {"season": 3, "full_name": "Alex Zamora", "age": 27, "origin_show": "Temptation Island", "origin_season": 9, "status": "Eliminated"},
    {"season": 3, "full_name": "Cody Wright", "age": 31, "origin_show": "Temptation Island", "origin_season": 9, "status": "Eliminated"},
    {"season": 3, "full_name": "Hannah Burns", "age": 24, "origin_show": "The Mole", "origin_season": 7, "status": "Unplaced"},
    {"season": 3, "full_name": "Quori-Tyler Bullock", "short_name": "QT", "age": 27, "origin_show": "The Circle", "origin_season": 6, "status": "Unplaced"},
    # Season 4
    {"season": 4, "full_name": "Dave Hand", "age": 38, "origin_show": "Married at First Sight Australia", "origin_season": 1, "status": "Winner"},
    {"season": 4, "full_name": "Sophie Willett", "age": 25, "origin_show": "Love Is Blind: UK", "origin_season": 2, "status": "Winner"},
    {"season": 4, "full_name": "Natalie Cruz", "age": 24, "origin_show": "Temptation Island", "origin_season": 9, "status": "Finalist"},
    {"season": 4, "full_name": "DeMari Davis", "age": 29, "origin_show": "Too Hot to Handle", "origin_season": 6, "status": "Finalist"},
    {"season": 4, "full_name": "Marissa George", "age": 34, "origin_show": "Love Is Blind", "origin_season": 7, "status": "Finalist"},
    {"season": 4, "full_name": "Ally Lewber", "age": 30, "origin_show": "Vanderpump Rules", "origin_season": 1, "status": "Finalist"},
    {"season": 4, "full_name": "Alison Ogden", "age": 25, "origin_show": "Building the Band", "origin_season": 1, "status": "Finalist"},
    {"season": 4, "full_name": "Yamen Sanders", "age": 31, "origin_show": "Love Island USA", "origin_season": 1, "status": "Finalist"},
    {"season": 4, "full_name": "Jimmy Sotos", "age": 29, "origin_show": "Social media personality", "origin_season": None, "status": "Finalist"},
    {"season": 4, "full_name": "Jimmy Presnell", "age": 30, "origin_show": "Love Is Blind", "origin_season": 6, "status": "Finalist"},
    {"season": 4, "full_name": "Kayla Richart", "age": 25, "origin_show": "Too Hot to Handle", "origin_season": 4, "status": "Eliminated"},
    {"season": 4, "full_name": "Weston Richey", "age": 25, "origin_show": "Love Island USA", "origin_season": 1, "status": "Eliminated"},
    {"season": 4, "full_name": "Brianna Balram", "short_name": "Bri", "age": 25, "origin_show": "Too Hot to Handle", "origin_season": 6, "status": "Eliminated"},
    {"season": 4, "full_name": "Hashim Moore", "age": 31, "origin_show": "Temptation Island", "origin_season": 9, "status": "Eliminated"},
]

TOO_HOT_TO_HANDLE_S1_CAST = [
    {"season": 1, "full_name": "Bryce Hirschberg", "age": 29, "residence": "Venice, California", "entered": "Episode 3", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Chloe Veitch", "age": 21, "residence": "Essex, England", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "David Birtwistle", "age": 28, "residence": "London, England", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Francesca Farago", "age": 27, "residence": "Vancouver, British Columbia, Canada", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Harry Jowsey", "age": 22, "residence": "Gold Coast, Queensland, Australia", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Kelechi Dyke", "short_name": "Kelz", "age": 27, "residence": "London, England", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Lydia Clyma", "age": 22, "residence": "Portsmouth, England", "entered": "Episode 6", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Nicole O'Brien", "age": 23, "residence": "County Cork, Ireland", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Rhonda Paul", "age": 27, "residence": "Atlanta, Georgia, United States", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Sharron Townsend", "age": 25, "residence": "Camden, New Jersey, USA", "entered": "Episode 1", "exited": "Episode 8", "status": "Winner"},
    {"season": 1, "full_name": "Kori Sampson", "age": 23, "residence": "Plymouth, England", "entered": "Episode 6", "exited": "Episode 8", "status": "Eliminated"},
    {"season": 1, "full_name": "Madison Wyborny", "age": 20, "residence": "Los Angeles, California, USA", "entered": "Episode 6", "exited": "Episode 8", "status": "Eliminated"},
    {"season": 1, "full_name": "Matthew Smith", "age": 29, "residence": "Highlands Ranch, Colorado, USA", "entered": "Episode 1", "exited": "Episode 6", "status": "Quit"},
    {"season": 1, "full_name": "Haley Cureton", "age": 20, "residence": "Jacksonville, Florida, USA", "entered": "Episode 1", "exited": "Episode 6", "status": "Eliminated"},
]

LOVE_IS_BLIND_US_CAST = [
    # Season 1
    {"season": 1, "full_name": "Lauren Speed", "age": 32, "occupation": "Content Creator", "result": "Married"},
    {"season": 1, "full_name": "Cameron Hamilton", "age": 28, "occupation": "Data Scientist", "result": "Married"},
    {"season": 1, "full_name": "Amber Pike", "age": 27, "occupation": "Ex-Tank Mechanic", "result": "Married"},
    {"season": 1, "full_name": "Matthew Barnett", "age": 27, "occupation": "Engineer", "result": "Married"},
    {"season": 1, "full_name": "Giannina Gibelli", "age": 25, "occupation": "Business Owner", "result": "Split at Wedding"},
    {"season": 1, "full_name": "Damian Powers", "age": 27, "occupation": "Ex-General Manager", "result": "Split at Wedding"},
    {"season": 1, "full_name": "Jessica Batten", "age": 34, "occupation": "Regional Manager", "result": "Split at Wedding"},
    {"season": 1, "full_name": "Mark Cuevas", "age": 24, "occupation": "Fitness Trainer", "result": "Split at Wedding"},
    {"season": 1, "full_name": "Kelly Chase", "age": 33, "occupation": "Holistic Health and Empowerment Coach", "result": "Split at Wedding"},
    {"season": 1, "full_name": "Kenny Barnes", "age": 27, "occupation": "Sales", "result": "Split at Wedding"},
    {"season": 1, "full_name": "Diamond Jack", "age": 28, "occupation": "Former NBA Dancer", "result": "Split before Wedding"},
    {"season": 1, "full_name": "Carlton Morton", "age": 34, "occupation": "Social Media Marketer", "result": "Split before Wedding"},
    {"season": 1, "full_name": "Danielle Drouin", "age": 27, "occupation": "Yoga Instructor", "result": "Split before Wedding"},
    {"season": 1, "full_name": "Rory Newbrough", "age": 28, "occupation": "Senior Consultant and Content Creator", "result": "Split before Wedding"},
    {"season": 1, "full_name": "Lexie Skipper", "age": 26, "occupation": "Sales Manager", "result": "Split before Wedding"},
    {"season": 1, "full_name": "Westley Baer", "age": 27, "occupation": "Sales Manager and Life Coach", "result": "Split before Wedding"},
    {"season": 1, "full_name": "Lauren Chamblin", "short_name": "LC", "age": 26, "occupation": "Recruiter and Account Executive", "result": "Not engaged"},
    # Season 2
    {"season": 2, "full_name": "Iyanna McNeely", "age": 27, "occupation": "Program Coordinator", "result": "Married"},
    {"season": 2, "full_name": "Jarrette Jones", "age": 32, "occupation": "Project Manager", "result": "Married"},
    {"season": 2, "full_name": "Danielle Ruhl", "age": 29, "occupation": "Associate Director of Marketing", "result": "Married"},
    {"season": 2, "full_name": "Nick Thompson", "age": 36, "occupation": "VP of Product Marketing", "result": "Married"},
    {"season": 2, "full_name": "Natalie Lee", "age": 29, "occupation": "Consulting Manager", "result": "Split at Wedding"},
    {"season": 2, "full_name": "Shayne Jansen", "age": 32, "occupation": "Realtor", "result": "Split at Wedding"},
    {"season": 2, "full_name": "Deepti Vempati", "age": 31, "occupation": "Information Data Analyst", "result": "Split at Wedding"},
    {"season": 2, "full_name": "Abhishek Chatterjee", "short_name": "Shake", "age": 33, "occupation": "Veterinarian and House DJ", "result": "Split at Wedding"},
    {"season": 2, "full_name": "Mallory Zapata", "age": 32, "occupation": "Communications Manager", "result": "Split at Wedding"},
    {"season": 2, "full_name": "Salvador Perez", "age": 31, "occupation": "Executive Assistant", "result": "Split at Wedding"},
    {"season": 2, "full_name": "Shaina Hurley", "age": 32, "occupation": "Freelance Hairstylist", "result": "Split before Wedding"},
    {"season": 2, "full_name": "Kyle Abrams", "age": 29, "occupation": "Glazier", "result": "Split before Wedding"},
    {"season": 2, "full_name": "Caitlin McKee", "age": 31, "occupation": "Medical Sales Professional", "result": "Split before Wedding"},
    {"season": 2, "full_name": "James Miller", "short_name": "Joey", "age": 30, "occupation": "Business Strategy Consultant", "result": "Split before Wedding"},
    # Season 3
    {"season": 3, "full_name": "Alexa Alfia", "age": 29, "occupation": "Insurance Manager", "result": "Married"},
    {"season": 3, "full_name": "Brennon Lemieux", "age": 32, "occupation": "Sales Manager", "result": "Married"},
    {"season": 3, "full_name": "Colleen Reed", "age": 25, "occupation": "Ballet Dancer and Digital PR Strategist", "result": "Married"},
    {"season": 3, "full_name": "Matt Bolton", "age": 27, "occupation": "VP of Aerospace Manufacturing & Co.", "result": "Married"},
    {"season": 3, "full_name": "Zanab Jaffrey", "age": 31, "occupation": "Flight Attendant", "result": "Split at Wedding"},
    {"season": 3, "full_name": "Cole Barnett", "age": 26, "occupation": "Realtor", "result": "Split at Wedding"},
    {"season": 3, "full_name": "Raven Ross", "age": 27, "occupation": "Pilates Instructor", "result": "Split at Wedding"},
    {"season": 3, "full_name": "Sikiru Alagbada", "short_name": "SK", "age": 34, "occupation": "Data Engineer", "result": "Split at Wedding"},
    {"season": 3, "full_name": "Nancy Rodriguez", "age": 31, "occupation": "Speech Pathologist and Real Estate Investor", "result": "Split at Wedding"},
    {"season": 3, "full_name": "Bartise Bowden", "age": 25, "occupation": "Accountant", "result": "Split at Wedding"},
]


def write_bronze_snapshot(filename: str, source_name: str, show_key: str, records: list[dict]) -> Path:
    BRONZE_DIR.mkdir(parents=True, exist_ok=True)
    out = BRONZE_DIR / filename
    payload = {
        "medallion_layer": "bronze",
        "source_name": source_name,
        "show_key": show_key,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_count": len(records),
        "records": records,
    }
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def main() -> None:
    files = [
        write_bronze_snapshot("bronze_perfect_match_cast.json", "wikipedia_contestant_table", "PERFECT_MATCH", PERFECT_MATCH_CAST),
        write_bronze_snapshot("bronze_thth_s1_cast.json", "wikipedia_season_cast", "TOO_HOT_TO_HANDLE", TOO_HOT_TO_HANDLE_S1_CAST),
        write_bronze_snapshot("bronze_lib_us_cast.json", "wikipedia_participants_table", "LOVE_IS_BLIND", LOVE_IS_BLIND_US_CAST),
    ]
    for f in files:
        print(f"[BRONZE] Wrote {f}")


if __name__ == "__main__":
    main()
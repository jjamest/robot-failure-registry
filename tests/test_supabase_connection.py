import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

def test_supabase_table_exists():
    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_KEY"]
    client = create_client(url, key)
    result = client.table("failure_records").select("id").limit(1).execute()
    # If table doesn't exist, supabase-py raises an exception
    assert result.data is not None

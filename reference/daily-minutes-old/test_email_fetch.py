"""Quick test script to manually fetch emails and see what happens."""
import asyncio
import sys
sys.path.insert(0, '/home/james/projs/lyla')

from src.services.mcp_server import get_mcp_server


async def test_fetch():
    """Test fetching emails."""
    print("Initializing MCP server...")
    server = get_mcp_server()

    print(f"Available tools: {list(server.tools.keys())}")

    if "fetch_emails" not in server.tools:
        print("ERROR: fetch_emails tool not available!")
        return

    print("\nFetching emails with query='newer_than:7d', max_results=10...")
    response = await server.execute_tool("fetch_emails", {
        "query": "newer_than:7d",
        "max_results": 10
    })

    print(f"\nSuccess: {response.success}")
    if response.success:
        print(f"Email count: {len(response.data)}")
        for i, email in enumerate(response.data[:3]):  # Show first 3
            print(f"\nEmail {i+1}:")
            print(f"  Subject: {email.get('subject', 'N/A')}")
            print(f"  From: {email.get('sender', 'N/A')}")
            print(f"  Date: {email.get('received_at', 'N/A')}")
    else:
        print(f"Error: {response.error}")


if __name__ == "__main__":
    asyncio.run(test_fetch())

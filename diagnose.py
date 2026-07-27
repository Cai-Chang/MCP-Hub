import asyncio
from fastmcp import Client

async def main():
    async with Client("http://localhost:8000/mcp") as client:
        # 1. 列出所有工具
        print("=== 所有工具 ===")
        tools = await client.list_tools()
        for tool in tools:
            print(f"  {tool.name}: {tool.description}")
        print()

        # 2. 查服务器状态
        print("=== 服务器状态 ===")
        result = await client.call_tool("gateway__list_servers", {})
        print(result)
        print()

        # 3. 查所有工具（自省）
        print("=== 自省工具列表 ===")
        result = await client.call_tool("gateway__list_all_tools", {})
        print(result)
        print()

        # 4. 试双下划线
        print("=== 测试 bing__bing_search ===")
        try:
            result = await client.call_tool("bing__bing_search", {"query": "人工智能"})
            print("双下划线 OK:", result)
        except Exception as e:
            print(f"双下划线 FAIL: {e}")

        # 5. 试单下划线
        print("\n=== 测试 bing_bing_search ===")
        try:
            result = await client.call_tool("bing_bing_search", {"query": "人工智能"})
            print("单下划线 OK:", result)
        except Exception as e:
            print(f"单下划线 FAIL: {e}")

asyncio.run(main())

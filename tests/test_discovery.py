import asyncio
from thingspanel_mcp.server import ThingsPanelServer


def test_managed_compact_discovery_and_confirmed_dispatch(monkeypatch):
    monkeypatch.setenv('THINGSPANEL_MANAGED_HTTP', '1')
    server = ThingsPanelServer().server
    manager = server._tool_manager
    assert {tool.name for tool in manager.list_tools()} == {'discover_tools', 'invoke_tool'}
    async def run():
        result = await manager.call_tool('discover_tools', {'query':'encore_device_update'})
        assert result['tools'][0]['name'] == 'encore_device_update'
        assert 'confirmed' in result['tools'][0]['inputSchema']['properties']
        preview = await manager.call_tool('invoke_tool', {'name':'encore_device_update','arguments':{'path_params':{'deviceID':'fixture'},'body':{'name':'new'}}})
        assert preview['confirmation_required']
        unknown = await manager.call_tool('invoke_tool', {'name':'made_up','arguments':{}})
        assert not unknown['ok']
    asyncio.run(run())

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from .conftest import PASSWORD, USER

GOOD = {"username": USER, "password": PASSWORD}


async def start(hass, data):
    flow = await hass.config_entries.flow.async_init(
        "vemer", context={"source": SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(flow["flow_id"], data)


async def test_creates_entry(hass, vemer):
    result = await start(hass, GOOD)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == GOOD
    assert result["result"].unique_id == "42"


async def test_wrong_password_then_retry(hass, vemer):
    result = await start(hass, {**GOOD, "password": "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], GOOD)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_server_down(hass, vemer):
    vemer.http_status = 503
    result = await start(hass, GOOD)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_duplicate_account(hass, vemer, entry):
    result = await start(hass, GOOD)
    assert result["reason"] == "already_configured"


async def test_reauth_updates_password(hass, vemer, entry):
    hass.config_entries.async_update_entry(entry, data={**GOOD, "password": "old"})
    flow = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"password": PASSWORD}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data == GOOD

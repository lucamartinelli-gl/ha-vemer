from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError

ENTITY = "climate.casa_1"


async def setup(hass, entry):
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def refresh(hass, entry):
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def call(hass, service, **data):
    await hass.services.async_call(
        "climate", service, {"entity_id": ENTITY, **data}, blocking=True
    )


async def test_program_state(hass, vemer, entry):
    await setup(hass, entry)
    state = hass.states.get(ENTITY)
    assert state.state == "auto"
    assert state.attributes["current_temperature"] == 19.4
    assert state.attributes["temperature"] == 20.0
    assert state.attributes["hvac_action"] == "heating"
    assert state.attributes["hvac_modes"] == ["off", "auto", "heat"]


async def test_manual_summer_state(hass, vemer, entry):
    vemer.statuses[1].update(
        cdStatoUser=2,
        flSummerUser=True,
        flCaldaiaON=False,
        flRefrigeratoreON=True,
        vlTSetPointUser=21.0,
    )
    await setup(hass, entry)
    state = hass.states.get(ENTITY)
    assert state.state == "cool"
    assert state.attributes["temperature"] == 21.0
    assert state.attributes["hvac_action"] == "cooling"


async def test_off_not_yet_received_by_thermostat(hass, vemer, entry):
    """Lettura reale: spento dall'app, termostato ancora in programma."""
    vemer.statuses[1].update(
        cdStatoUser=3, vlTSetPointUser=6, flCaldaiaON=False, vlTSetPointMithos=17
    )
    await setup(hass, entry)
    state = hass.states.get(ENTITY)
    assert state.state == "off"
    assert state.attributes["temperature"] == 6
    assert state.attributes["hvac_action"] == "off"


async def test_program_follows_thermostat_setpoint(hass, vemer, entry):
    vemer.statuses[1].update(vlTSetPointMithos=17.0, vlTSetPointUser=20.0)
    await setup(hass, entry)
    assert hass.states.get(ENTITY).attributes["temperature"] == 17.0


async def test_unknown_mode_is_not_guessed(hass, vemer, entry):
    vemer.statuses[1]["cdStatoUser"] = 99
    await setup(hass, entry)
    assert hass.states.get(ENTITY).state == "unknown"


async def test_set_temperature_goes_manual(hass, vemer, entry):
    await setup(hass, entry)
    await call(hass, "set_temperature", temperature=21.5)
    sent = vemer.sent("SetMode")[0]
    assert sent["idMithos"] == 1
    assert sent["cdStatoMithos"] == 2
    assert sent["vlTManuale"] == 21.5
    assert "vlMinutiManuale" not in sent


async def test_auto_uses_last_program_of_season(hass, vemer, entry):
    vemer.statuses[1]["cdStatoUser"] = 2
    await setup(hass, entry)
    await call(hass, "set_hvac_mode", hvac_mode="auto")
    sent = vemer.sent("SetMode")[0]
    assert (sent["cdStatoMithos"], sent["idProgramma"]) == (1, 7)


async def test_auto_without_program_fails(hass, vemer, entry):
    vemer.statuses[1]["idUltimoProgrammaWinter"] = 0
    await setup(hass, entry)
    with pytest.raises(HomeAssistantError):
        await call(hass, "set_hvac_mode", hvac_mode="auto")
    assert not vemer.sent("SetMode")


async def test_heat_keeps_manual_temperature(hass, vemer, entry):
    await setup(hass, entry)
    await call(hass, "set_hvac_mode", hvac_mode="heat")
    assert vemer.sent("SetMode")[0]["vlTManuale"] == 21.0


async def test_turn_off(hass, vemer, entry):
    await setup(hass, entry)
    await call(hass, "turn_off")
    assert vemer.sent("SetMithosOff")[0]["idMithos"] == 1


async def test_rejected_command_raises(hass, vemer, entry):
    await setup(hass, entry)
    vemer.errors["SetMithosOff", 1] = 5
    with pytest.raises(HomeAssistantError):
        await call(hass, "turn_off")


async def test_app_login_pauses_polling(hass, vemer, entry, freezer):
    await setup(hass, entry)
    vemer.expire()
    logins = vemer.logins
    vemer.statuses[1]["vlTInterna"] = 22.0

    await refresh(hass, entry)
    freezer.tick(timedelta(minutes=14))
    calls = len(vemer.calls)
    await refresh(hass, entry)
    assert len(vemer.calls) == calls
    assert vemer.logins == logins
    assert hass.states.get(ENTITY).attributes["current_temperature"] == 19.4

    freezer.tick(timedelta(minutes=2))
    await refresh(hass, entry)
    assert vemer.logins == logins + 1
    assert hass.states.get(ENTITY).attributes["current_temperature"] == 22.0

    vemer.expire()
    await refresh(hass, entry)
    assert vemer.logins == logins + 2


async def test_app_login_during_startup(hass, vemer, entry, monkeypatch):
    reply = vemer.reply

    def reply_then_expire(name, data):
        result = reply(name, data)
        if name == "GetMithosListV3":
            vemer.expire()
        return result

    monkeypatch.setattr(vemer, "reply", reply_then_expire)
    await setup(hass, entry)
    assert hass.states.get(ENTITY).state == "auto"


async def test_command_ends_pause_and_sees_panel_change(hass, vemer, entry):
    await setup(hass, entry)
    vemer.expire()
    await refresh(hass, entry)
    vemer.statuses[1].update(flFunzionamentoLocaleUser=True, vlTInterna=22.0)

    await call(hass, "set_temperature", temperature=20)
    assert len(vemer.sent("Unlock")) == 1
    assert vemer.sent("SetMode")[-1]["tokenGUID"] == vemer.token
    await refresh(hass, entry)
    assert hass.states.get(ENTITY).attributes["current_temperature"] == 22.0


async def test_thermostat_offline(hass, vemer, entry):
    vemer.statuses[1]["flRitardoComunicazione"] = True
    await setup(hass, entry)
    assert hass.states.get(ENTITY).state == "unavailable"


async def test_one_broken_device_does_not_hide_the_other(hass, vemer, entry):
    vemer.statuses[2] = dict(vemer.statuses[1])
    vemer.errors["GetStatus", 1] = 5
    await setup(hass, entry)
    assert hass.states.get(ENTITY).state == "unavailable"
    assert hass.states.get("climate.casa_2").state == "auto"


async def test_cloud_down_and_back(hass, vemer, entry):
    await setup(hass, entry)
    vemer.http_status = 503
    await refresh(hass, entry)
    assert hass.states.get(ENTITY).state == "unavailable"
    vemer.http_status = 200
    await refresh(hass, entry)
    assert hass.states.get(ENTITY).state == "auto"


async def test_changed_password_asks_reauth(hass, vemer, entry):
    vemer.login_code = 1
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert hass.config_entries.flow.async_progress()[0]["context"]["source"] == "reauth"


async def test_unload(hass, vemer, entry):
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    ("service", "data", "command"),
    [
        ("set_temperature", {"temperature": 20}, "SetMode"),
        ("turn_on", {}, "SetMode"),
        ("turn_off", {}, "SetMithosOff"),
    ],
)
async def test_command_unlocks_panel_first(hass, vemer, entry, service, data, command):
    vemer.statuses[1]["flFunzionamentoLocaleUser"] = True
    await setup(hass, entry)
    await call(hass, service, **data)
    names = [name for name, _ in vemer.calls]
    assert names.index("Unlock") < names.index(command)


async def test_no_unlock_when_not_locked(hass, vemer, entry):
    await setup(hass, entry)
    await call(hass, "turn_off")
    assert not vemer.sent("Unlock")

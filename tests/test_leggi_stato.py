from tools import leggi_stato

from .conftest import PASSWORD, USER, FakeVemer


def test_only_reads_hides_secrets_and_recovers_session(monkeypatch, capsys):
    """L'app fa login prima di ogni lettura e invalida la sessione dello script."""
    fake = FakeVemer()
    fake.statuses[1] |= {"cdSSID": "rete-segreta", "cdMACAddress": "mac-segreto"}
    calls = []

    def post(path, payload):
        name = path.rsplit("/", 1)[-1]
        calls.append(name)
        return fake.reply(name, payload)

    monkeypatch.setattr(leggi_stato, "post", post)

    def answer(_=""):
        fake.expire()
        return USER

    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr("getpass.getpass", lambda: PASSWORD)
    leggi_stato.main()

    output = capsys.readouterr().out
    assert output.count('"cdStatoUser": 1') == len(leggi_stato.STEPS)
    assert calls.count("Login") == 1 + len(leggi_stato.STEPS)
    for secret in (USER, PASSWORD, fake.token, "Casa 1", "segret"):
        assert secret not in output
    assert set(calls) == {"Login", "GetMithosListV3", "GetStatus", "GetMithosSettings"}

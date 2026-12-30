import json
import threading
import time
import urllib.error
import urllib.request

import pytest
from conftest import CREATOR, MINT, address

from pumpwatch.dashboard import pages, server
from pumpwatch.dashboard.board import Board, Tail, links
from pumpwatch.dashboard.worker import Worker


@pytest.fixture
def pinged(market):
    market.now = time.time()
    market.launch()
    market.now += 5
    market.buyers(20, mult=1.5)
    market.wait(30)
    market.collector.save()
    pages.cache.clear()
    return market


def first_row(store):
    board = Board(store)
    board.refresh()
    [row] = board.state()["rows"]
    return row


def test_live_ping(pinged):
    pinged.now += 5
    pinged.trade(mult=3)
    pinged.wait(2)
    row = first_row(pinged.store)
    assert row["status"] == "live"
    assert row["mult"] == pytest.approx(3)
    assert (row["buyers"], row["holding"]) == (20, 20)
    [ping] = row["pings"]
    assert (ping["tier"], ping["at"], ping["mult"]) == ("early", 35, 1.5)
    assert ping["best"] == ping["now"] == pytest.approx(2)
    assert row["launched"] == pytest.approx(pinged.now - 42, abs=0.2)
    assert row["warnings"] == []


def test_finished_ping(pinged):
    pinged.now += 5
    pinged.trade(mult=0.3, is_buy=False)
    pinged.wait(900)
    board = Board(pinged.store)
    board.refresh()
    state = board.state()
    assert state["rows"][0]["status"] == "done"
    assert state["rows"][0]["pings"][0]["now"] == pytest.approx(0.2)
    assert (state["settled"], state["went_up"]) == (1, 0)


def test_tokens_still_moving_count_in_the_summary(pinged):
    pinged.now += 5
    pinged.trade(mult=6)
    pinged.wait(2)
    board = Board(pinged.store)
    board.refresh()
    assert board.state()["settled"] == 0
    for ping in board.pings:
        ping["unix"] -= 1000
    state = board.state()
    assert state["rows"][0]["status"] == "live"
    assert (state["settled"], state["went_up"]) == (1, 1)


def test_one_row_per_token_even_with_two_pings(pinged):
    pinged.buyers(30, start=200, mult=2)
    pinged.wait(150)
    row = first_row(pinged.store)
    assert [ping["tier"] for ping in row["pings"]] == ["early", "late180"]
    assert [round(ping["now"], 2) for ping in row["pings"]] == [1.33, 1]


def test_ping_whose_tracking_was_interrupted(pinged):
    pinged.store.save("live.json", {})
    row = first_row(pinged.store)
    assert row["status"] == "stopped"
    assert row["mult"] is None
    assert row["holding"] == 20


def test_warnings(pinged):
    pinged.trade(wallet=1, is_buy=False, sol=2, mult=1.2)
    pinged.buyers(15, is_buy=False, mult=1.1)
    pinged.wait(2)
    assert first_row(pinged.store)["warnings"] == ["creator sold", "few holders"]


def test_recording_or_not(pinged):
    board = Board(pinged.store)
    pinged.store.save("status.json", {"unix": time.time()})
    assert board.state()["recording"]
    pinged.store.save("status.json", {"unix": time.time() - 60})
    assert not board.state()["recording"]


def test_only_web_links_are_kept():
    found = {"twitter": "https://x.com/a", "website": "javascript:alert(1)", "telegram": None}
    assert links(found) == {"twitter": "https://x.com/a"}
    assert links(None) == {}


def test_follow_a_wallet(pinged):
    board = Board(pinged.store)
    assert board.follow(address(100), True) == [address(100)]
    assert board.follow(address(101), True) == [address(100), address(101)]
    assert board.follow(address(100), False) == [address(101)]
    for wrong in ("nothing", None, 3):
        with pytest.raises(ValueError):
            board.follow(wrong, True)


def test_empty_folder(market):
    board = Board(market.store)
    board.refresh()
    state = board.state()
    assert state["rows"] == [] and state["status"] is None and not state["recording"]


def test_tail_waits_for_the_end_of_the_line(tmp_path):
    path = tmp_path / "file.jsonl"
    tail = Tail(path)
    assert tail.read() == []
    path.write_text('{"a": 1}\n{"a"')
    assert tail.read() == [{"a": 1}]
    path.write_text('{"a": 1}\n{"a": 2}\nbroken\n')
    assert tail.read() == [{"a": 2}]
    path.write_text('{"a": 3}\n')
    assert tail.read() == [{"a": 3}]


# The pages, asked like a browser does


@pytest.fixture
def ask(pinged, monkeypatch):
    monkeypatch.setattr(Board, "refresh_price", lambda self: None)
    pinged.now += 5
    pinged.trade(wallet=100, is_buy=False, sol=1.5, mult=2)
    pinged.wait(900)
    pinged.collector.save()
    web = server.make_server(pinged.store, 0)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    root = f"http://127.0.0.1:{web.server_port}"

    def ask(path, body=None, **headers):
        data = None if body is None else json.dumps(body).encode()
        headers = {name.replace("_", "-"): value for name, value in headers.items()}
        try:
            answer = urllib.request.urlopen(urllib.request.Request(root + path, data, headers))
        except urllib.error.HTTPError as error:
            answer = error
        text = answer.read()
        is_json = answer.headers["Content-Type"] == "application/json"
        return answer.status, json.loads(text) if is_json else text

    yield ask
    web.shutdown()
    web.server_close()
    web.worker.stop()


def test_files(ask):
    for name in ("", "style.css", "app.js", "gabarito.woff2"):
        assert ask(f"/{name}")[0] == 200
    for name in ("server.py", "../server.py", "..%2fserver.py", "OFL.txt"):
        assert ask(f"/{name}")[0] == 404


def test_every_page_gives_data(ask):
    status, state = ask("/api/state")
    assert status == 200 and state["rows"][0]["mint"] == MINT

    status, token = ask(f"/api/token?address={MINT}")
    assert (status, token["symbol"], token["status"]) == (200, "TEST", "done")
    assert len(token["trades"]) == 21
    assert token["moments"][-1]["sellers"] == 1

    status, rule = ask("/api/rule?start=30&gains=1.01:stake,2:0.5&entry_cost=0&exit_cost=0")
    assert (status, rule["tokens"], rule["recorded"]) == (200, 1, 1)
    assert rule["trades"][0]["bought_at"] == 30
    assert sum(sale["share"] for sale in rule["trades"][0]["sales"]) == pytest.approx(1)
    assert ask("/api/rule?start=spotted&wait=dip&move=0.99")[1]["tokens"] == 0

    status, creators = ask("/api/creators?min_tokens=1")
    assert (status, creators["rows"][0]["address"]) == (200, CREATOR)
    status, creator = ask(f"/api/creator?address={CREATOR}")
    assert (status, creator["rows"][0]["mint"]) == (200, MINT)

    status, wallets = ask("/api/wallets?min_tokens=2")
    assert (status, wallets["wallets"], wallets["rows"]) == (200, 20, [])
    status, wallet = ask(f"/api/wallet?address={address(100)}")
    assert (status, wallet["profit"], wallet["winning"]) == (200, 0.5, 1)

    assert ask("/api/rules")[0] == 200
    assert ask("/api/groups") == (200, {"groups": []})


def test_token_that_was_never_spotted(ask, pinged):
    pinged.launch(mint=address(50), symbol="QUIET")
    pinged.now += 3
    pinged.trade(mint=50, mult=1.2)
    pinged.wait(2)
    page = f"/api/token?address={address(50)}"
    assert ask(page)[1]["status"] == "stopped"
    pinged.collector.save()
    token = ask(page)[1]
    assert (token["status"], token["symbol"], token["row"]) == ("live", "QUIET", None)
    assert token["mult"] == pytest.approx(1.2, abs=0.01)


def test_the_calculations_start_again_after_a_crash():
    worker = Worker()
    try:
        worker.call(len, "abc")
        for process in worker.pool._processes.values():
            process.kill()
            process.join()
        assert worker.call(len, "abc") == 3
    finally:
        worker.stop()


def test_clear_errors(ask):
    assert ask("/api/token?address=unknown") == (
        404,
        {"error": "This token is not in what you recorded."},
    )
    assert ask("/api/wallet?address=unknown")[0] == 404
    assert ask("/api/creator?address=unknown")[0] == 404
    assert ask("/api/nothing")[0] == 404
    assert ask("/api/rule?hold=abc")[0] == 400
    assert ask("/api/rule?hold=nan")[0] == 400
    assert ask("/api/rule?wait=luck")[0] == 400
    for gains in ("2", "2:", "0.5:1", "2:3", "2:half", ",".join(["2:0.1"] * 11)):
        assert ask(f"/api/rule?gains={gains}")[0] == 400, gains
    assert ask("/api/rule?stop_loss=3") == (
        400,
        {"error": "stop_loss must be between 0.01 and 0.99"},
    )


def test_other_websites_are_refused(ask):
    wallet = {"wallet": address(100), "follow": True}
    kind = {"Content_Type": "application/json"}
    assert ask("/api/state", Host="evil.example")[0] == 403
    assert ask("/api/follow", wallet, Origin="https://evil.example", **kind)[0] == 403
    assert ask("/api/follow", wallet, Content_Type="text/plain")[0] == 403
    assert ask("/api/state")[1]["followed"] == []
    assert ask("/api/follow", wallet, **kind) == (200, {"followed": [address(100)]})
    assert ask("/api/follow", {"wallet": "x"}, **kind)[0] == 400
    assert ask("/api/follow", [], **kind)[0] == 400

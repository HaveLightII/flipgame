import copy
import csv
import http.server
import importlib.util
import io
import os
import random
import tempfile
import threading
import types
import unittest
import urllib.parse
from unittest import mock

from flipgame import cli as main
from flipgame import history, npc


def makeGame(players=("A", "B")):
    path = os.path.join(tempfile.mkdtemp(), "db.json")
    gm = main.GameManager(main.LocalDB(path))
    gm.init_game("room", players[0], len(players))
    for p in players[1:]:
        gm.join_game("room", p)
    return gm


class ParseTest(unittest.TestCase):
    def testValid(self):
        self.assertEqual(main.parse_pos_and_side("a1 b"), (0, 0))
        self.assertEqual(main.parse_pos_and_side("D4 白"), (15, 1))

    def testInvalid(self):
        for s in ["", "A1", "E1 0", "A5 0", "A1 x", "11 0", "A 0"]:
            self.assertEqual(main.parse_pos_and_side(s), (None, None), s)


class LogicTest(unittest.TestCase):
    def testJoinAndSetup(self):
        gm = makeGame()
        s = gm.get_state()
        self.assertEqual(s["status"], "setup")
        ok, _ = gm.place_king_setup(s, "x", ["A1 0", "B1 1"])
        self.assertTrue(ok)
        self.assertEqual(gm.get_state()["status"], "playing")

    def testDoubleLineChooseOne(self):
        s = playingState({})
        gm = memoryGame(("A", "B"))
        gm.save_state(s)
        for idx in (2, 3, 8):
            s["board"][idx] = {"side": 0, "king": False}
        for idx in (1, 4):
            s["board"][idx] = {"side": 1, "king": False}
        s["board"][12] = {"side": 0, "king": True}
        s["board"][15] = {"side": 1, "king": True}
        ok, _ = gm.play_turn(s, "A", "A1 0")
        self.assertTrue(ok)
        self.assertIn("pending", s)
        self.assertEqual(len(s["pending"]["lines"]), 2)
        self.assertEqual(s["scores"]["A"], 0)
        ci = next(i for i, line in enumerate(s["pending"]["lines"]) if 12 in line)
        ok, _ = gm.choose_line(s, "A", ci)
        self.assertTrue(ok)
        self.assertEqual(s["scores"]["A"], 1)
        self.assertEqual(s["kings_held"]["A"], 1)
        self.assertIsNotNone(s["board"][1])

    def testRowMatchScoresAndKeepsMessage(self):
        gm = makeGame()
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 0
        s["board"][0] = {"side": 0, "king": False}
        s["board"][1] = {"side": 0, "king": False}
        s["board"][2] = {"side": 1, "king": False}
        s["board"][4] = {"side": 1, "king": False}
        ok, _ = gm.play_turn(s, "A", "D1 0")
        self.assertTrue(ok)
        s = gm.get_state()
        self.assertEqual(s["scores"]["A"], 1)
        self.assertIn("拿走第 1 列", s["msg"])
        self.assertEqual(s["board"][0:4], [None] * 4)
        self.assertEqual(s["turn_index"], 1)

    def testOccupiedRejected(self):
        gm = makeGame()
        s = gm.get_state()
        s["status"] = "playing"
        s["board"][5] = {"side": 0, "king": False}
        self.assertFalse(gm.play_turn(s, "A", "B2 0")[0])

    def testEliminationTurnOrder(self):
        gm = makeGame(("A", "B", "C"))
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 0
        s["kings_taken_count"] = 2
        s["kings_held"] = {"A": 1, "B": 0, "C": 1}
        s["board"][0] = {"side": 0, "king": False}
        s["board"][1] = {"side": 0, "king": False}
        s["board"][2] = {"side": 1, "king": False}
        ok, _ = gm.play_turn(s, "A", "D1 0")
        self.assertTrue(ok)
        s = gm.get_state()
        self.assertEqual(s["players"], ["A", "C"])
        self.assertEqual(main.currentPlayer(s), "C")
        self.assertIn("有人淘汰", s["msg"])

    def testResetRestoresAllPlayers(self):
        gm = makeGame(("A", "B", "C"))
        s = gm.get_state()
        s["players"] = ["A", "C"]
        s["all_players"] = ["A", "B", "C"]
        s["status"] = "finished"
        gm.save_state(s)
        gm.reset_game()
        self.assertEqual(gm.get_state()["players"], ["A", "B", "C"])

    def testNoOverCountedGameOver(self):
        gm = makeGame()
        s = gm.get_state()
        s["kings_taken_count"] = 2
        s["kings_held"] = {"A": 2, "B": 0}
        self.assertTrue(gm.check_end_condition(s))
        self.assertEqual(s["winner"], "A")


class RuleBalanceTest(unittest.TestCase):
    def finish(self, scores, kings, last, players=("A", "B")):
        gm = makeGame(players)
        s = gm.get_state()
        s["scores"] = dict(scores)
        s["kings_held"] = dict(kings)
        s["last_score"] = dict(last)
        gm.finalize_game(s, list(players))
        return s

    def testHigherScoreWins(self):
        s = self.finish({"A": 1, "B": 2}, {"A": 1, "B": 1}, {"A": 9, "B": 3})
        self.assertEqual(s["winner"], "B")
        self.assertFalse(s["draw"])

    def testTieBrokenByKings(self):
        s = self.finish({"A": 2, "B": 2}, {"A": 0, "B": 1}, {"A": 9, "B": 3})
        self.assertEqual(s["winner"], "B")

    def testTieBrokenByLaterScorer(self):
        s = self.finish({"A": 2, "B": 2}, {"A": 1, "B": 1}, {"A": 4, "B": 7})
        self.assertEqual(s["winner"], "B")

    def testTieIsNotGivenToFirstSeat(self):
        s = self.finish({"A": 2, "B": 2}, {"A": 1, "B": 1}, {"A": 8, "B": 5})
        self.assertEqual(s["winner"], "A")
        s = self.finish({"A": 2, "B": 2}, {"A": 1, "B": 1}, {"A": 5, "B": 8})
        self.assertEqual(s["winner"], "B")

    def testFullTieIsDraw(self):
        s = self.finish({"A": 0, "B": 0}, {"A": 0, "B": 0}, {"A": -1, "B": -1})
        self.assertIsNone(s["winner"])
        self.assertTrue(s["draw"])
        self.assertEqual(s["status"], "finished")
        self.assertIn("和局", s["msg"])

    def playerOneMatch(self, gm, scoreA=0, scoreB=0):
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 0
        s["kings_taken_count"] = 2
        s["kings_held"] = {"A": 1, "B": 1}
        s["scores"] = {"A": scoreA, "B": scoreB}
        s["board"][0] = {"side": 0, "king": False}
        s["board"][1] = {"side": 0, "king": False}
        s["board"][2] = {"side": 1, "king": False}
        return s

    def testLeadOfTwoEndsGame(self):
        gm = makeGame()
        s = self.playerOneMatch(gm, scoreA=1, scoreB=0)
        ok, _ = gm.play_turn(s, "A", "D1 0")
        self.assertTrue(ok)
        s = gm.get_state()
        self.assertEqual(s["scores"]["A"], 2)
        self.assertEqual(s["status"], "finished")
        self.assertEqual(s["winner"], "A")

    def testLeadOfOneContinues(self):
        gm = makeGame()
        s = self.playerOneMatch(gm, scoreA=0, scoreB=0)
        ok, _ = gm.play_turn(s, "A", "D1 0")
        self.assertTrue(ok)
        s = gm.get_state()
        self.assertEqual(s["scores"]["A"], 1)
        self.assertEqual(s["status"], "playing")

    def testThresholdIndependentOfRoomSize(self):
        gm = makeGame(("A", "B", "C", "D"))
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 0
        s["kings_taken_count"] = 2
        s["kings_held"] = {"A": 1, "B": 1, "C": 0, "D": 0}
        s["scores"] = {"A": 1, "B": 0, "C": 0, "D": 0}
        s["board"][0] = {"side": 0, "king": False}
        s["board"][1] = {"side": 0, "king": False}
        s["board"][2] = {"side": 1, "king": False}
        ok, _ = gm.play_turn(s, "A", "D1 0")
        self.assertTrue(ok)
        s = gm.get_state()
        self.assertEqual(s["status"], "finished")
        self.assertEqual(s["winner"], "A")

    def testLastScoreAndMovesRecorded(self):
        gm = makeGame()
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 0
        s["board"][0] = {"side": 0, "king": False}
        s["board"][1] = {"side": 0, "king": False}
        s["board"][2] = {"side": 1, "king": False}
        gm.play_turn(s, "A", "D1 0")
        s = gm.get_state()
        self.assertEqual(s["moves"], 1)
        self.assertEqual(s["last_score"]["A"], 1)
        self.assertEqual(s["last_score"]["B"], -1)

    def testFullBoardEndsGame(self):
        gm = makeGame()
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 0
        sides = [1, 0, 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 1, 1, 1, None]
        for i, v in enumerate(sides):
            s["board"][i] = None if v is None else {"side": v, "king": False}
        s["scores"] = {"A": 1, "B": 0}
        s["last_score"] = {"A": 0, "B": -1}
        ok, _ = gm.play_turn(s, "A", "D4 0")
        self.assertTrue(ok)
        s = gm.get_state()
        self.assertEqual(s["status"], "finished")
        self.assertIn("棋盤已滿", s["msg"])
        self.assertIsNotNone(s["winner"])

    def testResetClearsNewFields(self):
        gm = makeGame()
        s = gm.get_state()
        s["draw"] = True
        s["moves"] = 9
        s["last_score"] = {"A": 5, "B": 2}
        s["status"] = "finished"
        gm.save_state(s)
        gm.reset_game()
        s = gm.get_state()
        self.assertFalse(s["draw"])
        self.assertEqual(s["moves"], 0)
        self.assertEqual(s["last_score"], {"A": -1, "B": -1})


class RedrawTest(unittest.TestCase):
    def testNoRedrawWhileWaitingOnUnchangedState(self):
        gm = makeGame()
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 1
        gm.save_state(s)
        gm.room_id = "room"

        calls = {"n": 0}

        def fakeSleep(_):
            calls["n"] += 1
            if calls["n"] >= 5:
                raise KeyboardInterrupt

        with mock.patch.object(main, "drawFrame") as draw, mock.patch.object(main.time, "sleep", fakeSleep):
            with self.assertRaises(KeyboardInterrupt):
                main.gameLoop(gm, "A", "room")
        self.assertEqual(draw.call_count, 1)

    def testRedrawWhenStateChanges(self):
        gm = makeGame()
        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 1
        gm.save_state(s)
        calls = {"n": 0}

        def fakeSleep(_):
            calls["n"] += 1
            if calls["n"] == 2:
                st = gm.get_state()
                st["board"][3] = {"side": 1, "king": False}
                gm.save_state(st)
            if calls["n"] >= 4:
                raise KeyboardInterrupt

        with mock.patch.object(main, "drawFrame") as draw, mock.patch.object(main.time, "sleep", fakeSleep):
            with self.assertRaises(KeyboardInterrupt):
                main.gameLoop(gm, "A", "room")
        self.assertEqual(draw.call_count, 2)


class DbErrorTest(unittest.TestCase):
    def testTransientFailureDoesNotEndGame(self):
        gm = makeGame()
        real = gm.db.get
        seq = {"n": 0}

        def flaky(key):
            seq["n"] += 1
            if seq["n"] <= 2:
                raise main.DBError("boom")
            return real(key)

        s = gm.get_state()
        s["status"] = "playing"
        s["turn_index"] = 1
        gm.save_state(s)
        stops = {"n": 0}

        def fakeSleep(_):
            stops["n"] += 1
            if stops["n"] >= 4:
                raise KeyboardInterrupt

        with mock.patch.object(gm.db, "get", flaky), mock.patch.object(main, "drawFrame") as draw, \
                mock.patch.object(main.time, "sleep", fakeSleep):
            with self.assertRaises(KeyboardInterrupt):
                main.gameLoop(gm, "A", "room")
        self.assertGreaterEqual(draw.call_count, 1)


class DependencyExitTest(unittest.TestCase):
    def testMissingPackageShowsInstallHint(self):
        error = ModuleNotFoundError("No module named 'cryptography'", name="cryptography")
        message = str(main.dependencyExit("cryptography", error))
        self.assertIn("缺少 cryptography", message)
        self.assertIn(main.sys.executable + " -m pip install cryptography", message)

    def testBrokenInstallShowsOriginalError(self):
        error = ImportError("DLL load failed while importing _rust")
        message = str(main.dependencyExit("cryptography", error))
        self.assertNotIn("缺少", message)
        self.assertIn("已安裝但無法載入", message)
        self.assertIn("DLL load failed while importing _rust", message)

    def testSubmoduleFailureIsNotReportedAsMissing(self):
        error = ModuleNotFoundError("No module named '_cffi_backend'", name="_cffi_backend")
        message = str(main.dependencyExit("cryptography", error))
        self.assertIn("_cffi_backend", message)
        self.assertNotIn("缺少", message)

    def testTermuxShowsPreloadAdvice(self):
        error = ImportError('dlopen failed: cannot locate symbol "PyLong_Type"')
        with mock.patch.object(main.sys, "executable", "/data/data/com.termux/files/usr/bin/python"):
            message = str(main.dependencyExit("cryptography", error))
        self.assertIn("LD_PRELOAD", message)
        self.assertIn("PyLong_Type", message)

    def reexecCall(self, error, executable="/data/data/com.termux/files/usr/bin/python", environ=None, exists=True):
        environ = {"PREFIX": "/data/data/com.termux/files/usr", "LD_PRELOAD": "/x/libtermux-exec.so"} if environ is None else environ
        with mock.patch.object(main.sys, "executable", executable), \
                mock.patch.dict(main.os.environ, environ, clear=True), \
                mock.patch.object(main.os.path, "exists", return_value=exists), \
                mock.patch.object(main.os, "execve") as execve:
            main.reexecWithLibpython(error)
        return execve

    def testTermuxReexecsWithLibpythonPreloaded(self):
        execve = self.reexecCall(ImportError("dlopen failed"))
        execve.assert_called_once()
        env = execve.call_args[0][2]
        self.assertTrue(env["LD_PRELOAD"].startswith("/x/libtermux-exec.so:"))
        self.assertTrue(env["LD_PRELOAD"].endswith(".so"))
        self.assertIn("libpython", env["LD_PRELOAD"])
        self.assertEqual(env["FLIPGAME_PRELOADED"], "1")
        self.assertEqual(execve.call_args[0][1][1:3], ["-m", "flipgame"])

    def testReexecSkippedWhenNotApplicable(self):
        termux = "/data/data/com.termux/files/usr/bin/python"
        self.assertFalse(self.reexecCall(ImportError("x"), executable="/usr/bin/python3").called)
        self.assertFalse(self.reexecCall(ImportError("x"), environ={"FLIPGAME_PRELOADED": "1"}).called)
        self.assertFalse(self.reexecCall(ImportError("x"), exists=False).called)
        missing = ModuleNotFoundError("No module named 'cryptography'", name="cryptography")
        self.assertFalse(self.reexecCall(missing).called)

    def testRoomCipherReportsRealCause(self):
        real = __import__
        def fakeImport(name, *args, **kwargs):
            if name.startswith("cryptography"):
                raise ImportError("libssl.so.3: cannot open shared object file")
            return real(name, *args, **kwargs)
        with mock.patch("builtins.__import__", fakeImport):
            with self.assertRaises(SystemExit) as ctx:
                main.RoomCipher("secret")
        self.assertIn("libssl.so.3", str(ctx.exception))


class MissingStateTest(unittest.TestCase):
    def testMissingStateRetriesThenStops(self):
        gm = makeGame()
        calls = {"n": 0}

        def vanishing(key):
            calls["n"] += 1
            return None

        with mock.patch.object(gm.db, "get", vanishing), mock.patch.object(main, "drawFrame"), \
                mock.patch.object(main.time, "sleep"):
            main.gameLoop(gm, "A", "room")
        self.assertEqual(calls["n"], main.MAX_FAILURES)

    def testMissingStateRecovers(self):
        gm = makeGame()
        real = gm.db.get
        seq = {"n": 0}

        def flaky(key):
            seq["n"] += 1
            return None if seq["n"] <= 2 else real(key)

        stops = {"n": 0}

        def fakeSleep(_):
            stops["n"] += 1
            if stops["n"] >= 4:
                raise KeyboardInterrupt

        with mock.patch.object(gm.db, "get", flaky), mock.patch.object(main, "drawFrame") as draw, \
                mock.patch.object(main.time, "sleep", fakeSleep):
            with self.assertRaises(KeyboardInterrupt):
                main.gameLoop(gm, "A", "room")
        self.assertGreaterEqual(draw.call_count, 1)


class FakeSheetServer:
    def __init__(self):
        self.rows = []
        self.visible = None
        self.postStatus = 200
        self.rawCsv = None
        self.liveStatus = 200
        self.liveQueries = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                live = self.path.startswith("/live")
                if live:
                    outer.liveQueries.append(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query))
                    if outer.liveStatus != 200:
                        self.send_response(outer.liveStatus)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                if outer.rawCsv is not None and not live:
                    body = outer.rawCsv.encode("utf-8")
                else:
                    rows = outer.rows if live or outer.visible is None else outer.rows[:outer.visible]
                    out = io.StringIO()
                    writer = csv.writer(out)
                    writer.writerow(["Timestamp", "key", "value", "token"])
                    for r in rows:
                        writer.writerow(["t"] + list(r))
                    body = out.getvalue().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                length = int(self.headers["Content-Length"])
                form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
                if outer.postStatus == 200:
                    outer.rows.append((form["entry.1"][0], form["entry.2"][0], form["entry.3"][0]))
                self.send_response(outer.postStatus)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@unittest.skipUnless(importlib.util.find_spec("requests"), "需要 requests")
class SheetDbTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeSheetServer()
        self.addCleanup(self.server.close)

    def makeDb(self):
        return main.SheetDB(self.server.url, self.server.url, ("entry.1", "entry.2", "entry.3"))

    def testRoundTrip(self):
        db = self.makeDb()
        db.ping()
        self.assertIsNone(db.get("room"))
        db.set("room", {"players": ["甲", "乙"], "turn": 1})
        self.assertEqual(db.get("room"), {"players": ["甲", "乙"], "turn": 1})

    def makeLiveDb(self):
        return main.SheetDB(self.server.url, self.server.url, ("entry.1", "entry.2", "entry.3"),
                            self.server.url + "live", "表單回覆 1")

    def testLiveReadSeesWritesWhileCsvIsStale(self):
        a, b = self.makeLiveDb(), self.makeLiveDb()
        a.set("room", {"v": 1})
        self.server.visible = 0
        self.assertEqual(b.get("room"), {"v": 1})
        query = self.server.liveQueries[-1]
        self.assertEqual(query["tqx"], ["out:csv"])
        self.assertEqual(query["sheet"], ["表單回覆 1"])
        self.assertEqual(query["headers"], ["1"])

    def testLiveFailureFallsBackToCsv(self):
        a, b = self.makeLiveDb(), self.makeLiveDb()
        a.set("room", {"v": 1})
        self.server.liveStatus = 404
        self.assertEqual(b.get("room"), {"v": 1})
        self.assertEqual(len(self.server.liveQueries), 1)

    def testLiveFailureWithoutCsvRaises(self):
        db = main.SheetDB(None, self.server.url, ("entry.1", "entry.2", "entry.3"), self.server.url + "live")
        self.server.liveStatus = 404
        with self.assertRaises(main.DBError):
            db.get("room")

    def testStaleCsvKeepsOwnWrite(self):
        db = self.makeDb()
        db.set("room", {"v": 1})
        self.server.visible = 0
        self.assertEqual(db.get("room"), {"v": 1})
        self.server.visible = None
        self.assertEqual(db.get("room"), {"v": 1})

    def testOlderSnapshotIgnored(self):
        a, b = self.makeDb(), self.makeDb()
        a.set("room", {"v": 1})
        self.assertEqual(b.get("room"), {"v": 1})
        b.set("room", {"v": 2})
        self.assertEqual(b.get("room"), {"v": 2})
        self.server.visible = 0
        self.assertEqual(b.get("room"), {"v": 2})
        self.assertEqual(a.get("room"), {"v": 1})
        self.server.visible = None
        self.assertEqual(a.get("room"), {"v": 2})

    def testShrunkenSheetAcceptedAfterManyReads(self):
        db = self.makeDb()
        db.set("room", {"v": 1})
        db.get("room")
        self.server.rows.clear()
        with mock.patch.object(main, "MAX_STALE_READS", 2):
            self.assertEqual(db.get("room"), {"v": 1})
            self.assertEqual(db.get("room"), {"v": 1})
            self.assertIsNone(db.get("room"))

    def testOtherWriterWins(self):
        a, b = self.makeDb(), self.makeDb()
        a.set("room", {"v": 1})
        self.assertEqual(b.get("room"), {"v": 1})
        b.set("room", {"v": 2})
        self.assertEqual(a.get("room"), {"v": 2})

    def testRowsAreEncrypted(self):
        self.makeDb().set("秘密房", {"players": ["甲"]})
        text = repr(self.server.rows)
        self.assertNotIn("秘密房", text)
        self.assertNotIn("players", text)

    def testForgedRowsIgnored(self):
        a, b = self.makeDb(), self.makeDb()
        a.set("room", {"v": 1})
        roomId, value, _ = self.server.rows[0]
        self.server.rows.append((roomId, '{"v": 9}', "x"))
        self.server.rows.append((roomId, value[:-8] + "AAAAAAAA", "y"))
        self.assertEqual(b.get("room"), {"v": 1})

    def testReplayedRowIgnored(self):
        a, b = self.makeDb(), self.makeDb()
        a.set("room", {"v": 1})
        a.set("room", {"v": 2})
        self.server.rows.append(self.server.rows[0])
        self.assertEqual(b.get("room"), {"v": 2})

    def testNonCsvResponse(self):
        self.server.rawCsv = "<html>Sign in</html>"
        with self.assertRaises(main.DBError):
            self.makeDb().ping()

    def testPostRejected(self):
        self.server.postStatus = 400
        with self.assertRaises(main.DBError):
            self.makeDb().set("room", {"v": 1})

    def testConnectionError(self):
        db = main.SheetDB("http://127.0.0.1:9/", "http://127.0.0.1:9/", ("a", "b", "c"))
        with self.assertRaises(main.DBError):
            db.ping()


class BuildDbTest(unittest.TestCase):
    def testDefaultBackend(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(main, "discoverEntries") as discover:
            db = main.buildDb(main.parseArgs([]))
        discover.assert_not_called()
        self.assertEqual(db.csvUrl, main.DEFAULT_CSV_URL)
        self.assertEqual(db.formUrl, main.DEFAULT_FORM_URL)
        self.assertEqual(db.entries, main.DEFAULT_FORM_ENTRIES)

    def testDefaultBackendUsesLiveRead(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            db = main.buildDb(main.parseArgs([]))
        self.assertIn(main.DEFAULT_SHEET_ID, db.liveUrl)
        self.assertEqual(db.sheetName, main.DEFAULT_SHEET_NAME)

    def testCustomCsvDisablesDefaultLive(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            db = main.buildDb(main.parseArgs(["--csv-url", "https://x/pub?output=csv", "--form-entries", "entry.7,entry.8,entry.9"]))
        self.assertIsNone(db.liveUrl)
        self.assertIsNone(db.sheetName)

    def testNoLiveAndExplicitSheetId(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            off = main.buildDb(main.parseArgs(["--no-live"]))
            custom = main.buildDb(main.parseArgs(["--sheet-id", "ABC", "--sheet-name", "S"]))
        self.assertIsNone(off.liveUrl)
        self.assertIn("/d/ABC/gviz/tq", custom.liveUrl)
        self.assertEqual(custom.sheetName, "S")

    def testCustomFormDiscoversEntries(self):
        entries = ("entry.1", "entry.2", "entry.3")
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(main, "discoverEntries", return_value=entries) as discover:
            db = main.buildDb(main.parseArgs(["--form-url", "https://x/formResponse"]))
        discover.assert_called_once_with("https://x/formResponse")
        self.assertEqual(db.entries, entries)

    def testExplicitEntriesSkipDiscovery(self):
        with mock.patch.object(main, "discoverEntries") as discover:
            db = main.buildDb(main.parseArgs(["--form-entries", "entry.7,entry.8,entry.9"]))
        discover.assert_not_called()
        self.assertEqual(db.entries, ("entry.7", "entry.8", "entry.9"))

    def testDiscoverEntries(self):
        class Resp:
            text = '<input name="entry.11"><input name="entry.22"><input name="entry.33"><input name="entry.11">'
            def raise_for_status(self): pass
        with mock.patch("requests.get", return_value=Resp()) as get:
            result = main.discoverEntries("https://docs.google.com/forms/d/e/ID/formResponse")
        self.assertEqual(result, ("entry.11", "entry.22", "entry.33"))
        self.assertEqual(get.call_args[0][0], "https://docs.google.com/forms/d/e/ID/viewform")

    def testDiscoverEntriesFromLoadData(self):
        class Resp:
            text = '<script>var FB_PUBLIC_LOAD_DATA_ = [null,[null,[[1,"Key",null,0,[[111]]],[2,"Value",null,0,[[222]]],[3,"Token",null,0,[[333]]]]]];</script>'
            def raise_for_status(self): pass
        with mock.patch("requests.get", return_value=Resp()):
            result = main.discoverEntries("https://docs.google.com/forms/d/e/ID/formResponse")
        self.assertEqual(result, ("entry.111", "entry.222", "entry.333"))

    def testDiscoverEntriesFails(self):
        class Resp:
            text = "<html></html>"
            def raise_for_status(self): pass
        with mock.patch("requests.get", return_value=Resp()):
            with self.assertRaises(main.DBError):
                main.discoverEntries("https://docs.google.com/forms/d/e/ID/formResponse")

    def testBadEntries(self):
        args = main.parseArgs(["--csv-url", "u", "--form-url", "f", "--form-entries", "entry.1,entry.2"])
        with self.assertRaises(main.DBError):
            main.buildDb(args)

    def testLocal(self):
        self.assertIsInstance(main.buildDb(main.parseArgs(["--local", "x.json"])), main.LocalDB)


def memoryGame(players):
    gm = main.GameManager(main.MemoryDB())
    gm.init_game("room", players[0], len(players))
    for p in players[1:]:
        gm.join_game("room", p)
    return gm


def playingState(board, players=("A", "B"), **fields):
    gm = memoryGame(players)
    s = gm.get_state()
    s["status"] = "playing"
    s["turn_index"] = 0
    for i, (side, king) in board.items():
        s["board"][i] = {"side": side, "king": king}
    s.update(fields)
    return s


class FixedRandom:
    def __init__(self, roll):
        self.roll = roll

    def random(self):
        return self.roll

    def choice(self, items):
        return items[0]

    def shuffle(self, items):
        pass


class NpcRulesTest(unittest.TestCase):
    def assertSame(self, state, sim, names):
        self.assertEqual([names[p] for p in sim.players], state["players"])
        for i, cell in enumerate(state["board"]):
            if cell is None:
                self.assertEqual((sim.b[i], sim.k[i]), (-1, False), i)
            else:
                self.assertEqual((sim.b[i], sim.k[i]), (cell["side"], cell["king"]), i)
        for seat, name in enumerate(names):
            self.assertEqual(sim.sc[seat], state["scores"][name])
            self.assertEqual(sim.kh[seat], state["kings_held"][name])
            self.assertEqual(sim.last[seat], state["last_score"][name])
        self.assertEqual((sim.kt, sim.moves), (state["kings_taken_count"], state["moves"]))
        self.assertEqual(sim.over, state["status"] == "finished")
        if not sim.over:
            self.assertEqual(names[sim.current()], main.currentPlayer(state))
        elif state["draw"] or state["winner"] == "無人":
            self.assertIsNone(sim.winner)
        else:
            self.assertEqual(names[sim.winner], state["winner"])

    def playRandomGame(self, count, seed):
        rng = random.Random(seed)
        players = [f"P{i}" for i in range(count)]
        gm = memoryGame(players)
        state = gm.get_state()
        gm.place_king_setup(state, players[0], [f"{main.index_to_coords(i)} {rng.randrange(2)}" for i in rng.sample(range(16), 2)])
        state = gm.get_state()
        names = list(state["players"])
        sim = npc.Sim.fromState(state)
        while state["status"] == "playing":
            cur = main.currentPlayer(state)
            if rng.random() < 0.7:
                move = npc.chooseMove(state, cur, "normal", rng)
                idx, side = move["idx"], move["side"]
            else:
                idx, side = rng.choice([(i, s) for i in range(16) if state["board"][i] is None for s in (0, 1)])
            self.assertTrue(gm.play_turn(state, cur, f"{main.index_to_coords(idx)} {side}")[0])
            sim.play(sim.current(), idx, side)
            if state.get("pending"):
                self.assertTrue(gm.choose_line(state, cur, 0)[0])
                sim.chooseLine(0)
            state = gm.get_state()
            self.assertSame(state, sim, names)
        return state

    def test_expert_failure_position_chooses_b1(self):
        board = [None] * 16
        def setc(c, s, king=False):
            board[(ord(c[0]) - 65) + (int(c[1]) - 1) * 4] = {"side": s, "king": king}
        setc("C1", 1); setc("D1", 1); setc("C2", 1); setc("D2", 0, True)
        setc("B3", 1); setc("C3", 1); setc("A4", 0, True)
        state = {"status": "playing", "players": ["牧臨", "NPC"], "turn_index": 1,
                 "board": board, "scores": {"牧臨": 0, "NPC": 0},
                 "kings_held": {"牧臨": 0, "NPC": 0}, "kings_taken_count": 0,
                 "last_score": {"牧臨": -1, "NPC": -1}, "moves": 5}
        move = npc.chooseMove(state, "NPC", "expert", random.Random(1))
        self.assertEqual(move["idx"], 1)

    def testSimMatchesGameManagerTwoPlayers(self):
        for seed in range(60):
            self.playRandomGame(2, seed)

    def testSimMatchesGameManagerThreePlayers(self):
        for seed in range(60):
            self.playRandomGame(3, seed)

    def testSimMatchesGameManagerFourPlayers(self):
        for seed in range(60):
            self.playRandomGame(4, seed)

    def testSimMatchesGameManagerAfterElimination(self):
        state = playingState(
            {0: (0, False), 1: (0, False), 2: (1, False), 4: (1, False)},
            ("A", "B", "C"),
            kings_taken_count=2,
            kings_held={"A": 1, "B": 0, "C": 1},
        )
        gm = memoryGame(("A", "B", "C"))
        gm.save_state(state)
        sim = npc.Sim.fromState(state)
        names = list(state["players"])
        self.assertTrue(gm.play_turn(state, "A", "D1 0")[0])
        sim.play(sim.current(), 3, 0)
        self.assertSame(gm.get_state(), sim, names)
        self.assertEqual(gm.get_state()["players"], ["A", "C"])

    def testSimUsesAllPlayersAfterElimination(self):
        state = playingState({}, ("A", "C"), all_players=["A", "B", "C"], kings_held={"A": 1, "B": 0, "C": 1})
        sim = npc.Sim.fromState(state)
        self.assertEqual((sim.n, sim.players), (3, [0, 2]))

    def testDecideDiffMatchesCli(self):
        self.assertEqual(npc.DECIDE_DIFF, main.DECIDE_DIFF)


class NpcChoiceTest(unittest.TestCase):
    rowBoard = {0: (0, False), 1: (0, False), 2: (1, False), 4: (1, False)}

    def scoringMoves(self, state):
        sim = npc.Sim.fromState(state)
        found = []
        for idx, side in npc.emptyMoves(sim):
            c = sim.clone()
            c.play(sim.current(), idx, side)
            if c.sc[sim.current()] > sim.sc[sim.current()]:
                found.append({"idx": idx, "side": side})
        return found

    def testMovesAreLegalForEveryLevel(self):
        state = playingState({5: (0, True), 6: (1, True), 9: (1, False)})
        for level in npc.LEVELS:
            for seed in range(5):
                move = npc.chooseMove(state, "A", level, random.Random(seed))
                self.assertIsNone(state["board"][move["idx"]])
                self.assertIn(move["side"], (0, 1))

    def testTakesAvailableScore(self):
        state = playingState(self.rowBoard)
        scoring = self.scoringMoves(state)
        self.assertTrue(scoring)
        for level in ("normal", "hard", "expert"):
            self.assertIn(npc.chooseMove(state, "A", level, random.Random(3)), scoring, level)

    def testPlayedMoveIsAcceptedByGameManager(self):
        state = playingState(self.rowBoard)
        gm = memoryGame(("A", "B"))
        gm.save_state(state)
        move = npc.chooseMove(state, "A", "hard", random.Random(1))
        ok, _ = gm.play_turn(state, "A", f"{main.index_to_coords(move['idx'])} {move['side']}")
        self.assertTrue(ok)

    def testEasyRollsRandomOrGreedy(self):
        state = playingState(self.rowBoard)
        first = npc.emptyMoves(npc.Sim.fromState(state))[0]
        randomPick = npc.chooseMove(state, "A", "easy", FixedRandom(0.0))
        self.assertEqual(randomPick, {"idx": first[0], "side": first[1]})
        greedyPick = npc.chooseMove(state, "A", "easy", FixedRandom(0.99))
        self.assertIn(greedyPick, self.scoringMoves(state))

    def testThreePlayersExpertUsesSearch(self):
        state = playingState(self.rowBoard, ("A", "B", "C"))
        move = npc.chooseMove(state, "A", "expert", random.Random(2))
        self.assertIn(move, self.scoringMoves(state))

    def testRejectsUnknownLevelAndWrongTurn(self):
        state = playingState({})
        with self.assertRaises(ValueError):
            npc.chooseMove(state, "A", "godlike")
        with self.assertRaises(ValueError):
            npc.chooseMove(state, "B", "normal")
        state["status"] = "finished"
        with self.assertRaises(ValueError):
            npc.chooseMove(state, "A", "normal")

    def testChooseKingsGivesTwoDistinctCells(self):
        gm = memoryGame(("A", "B"))
        state = gm.get_state()
        setupName = main.currentPlayer(state)
        for seed in range(20):
            kings = npc.chooseKings(state, setupName, random.Random(seed))
            self.assertEqual(len(kings), 2)
            self.assertNotEqual(kings[0]["idx"], kings[1]["idx"])
            for line in npc.LINES:
                self.assertFalse(
                    kings[0]["idx"] in line and kings[1]["idx"] in line and kings[0]["side"] == kings[1]["side"]
                )
            texts = [f"{main.index_to_coords(k['idx'])} {k['side']}" for k in kings]
            self.assertTrue(gm.place_king_setup(copy.deepcopy(state), setupName, texts)[0])

    def testExpertTakesBothKingsOnKingLine(self):
        sides = [0, 1, 1, 1, None, None, 1, 1, 1, 1, 1, 0, None, 1, None, None]
        board = {i: (side, i in (8, 10)) for i, side in enumerate(sides) if side is not None}
        state = playingState(board)
        self.assertEqual(npc.chooseMove(state, "A", "expert", random.Random(1))["idx"], 15)

    def testSearchPrefersImmediateWin(self):
        # 2026-12-21 實局第 20 手前：A1 任一面立即完成第 2 列奪王獲勝，
        # B1 黑也必勝但拖延至第 22 手；終局價值須依距離衰減。
        board = {4: (1, False), 5: (0, False), 6: (0, False), 7: (0, True),
                 11: (0, False), 12: (1, False), 13: (0, False), 14: (0, False),
                 15: (0, False)}
        state = playingState(board, ("HaveLight", "NPC"), turn_index=1,
                             scores={"HaveLight": 1, "NPC": 2},
                             kings_held={"HaveLight": 0, "NPC": 1},
                             kings_taken_count=1, moves=19)
        for level in ("hard", "expert"):
            for seed in range(20):
                move = npc.chooseMove(state, "NPC", level, random.Random(seed))
                self.assertEqual(move["idx"], 0, level)

    def testChooseKingsRejectsPlayingState(self):
        with self.assertRaises(ValueError):
            npc.chooseKings(playingState({}), "A")


class HistoryTest(unittest.TestCase):
    def testExportImportReplayAndReview(self):
        gm, npcList = main.startSolo("玩家1", 2)
        state = gm.get_state()
        hist = history.historyObserve(None, None, copy.deepcopy(state), "單人")
        rng = random.Random(42)
        guard = 0
        while state["status"] in ("setup", "playing") and guard < 100:
            guard += 1
            prev = copy.deepcopy(state)
            cur = main.currentPlayer(state)
            if cur in npcList:
                main.npcAct(gm, state, cur, "normal", rng)
            elif state["status"] == "setup":
                kings = npc.chooseKings(state, cur, rng)
                gm.place_king_setup(state, cur, [f"{main.index_to_coords(k['idx'])} {k['side']}" for k in kings])
            elif state.get("pending"):
                gm.choose_line(state, cur, 0)
            else:
                move = npc.chooseMove(state, cur, "normal", rng)
                gm.play_turn(state, cur, f"{main.index_to_coords(move['idx'])} {move['side']}")
            state = gm.get_state()
            hist = history.historyObserve(hist, prev, copy.deepcopy(state), "單人")
        self.assertEqual(state["status"], "finished")
        self.assertFalse(hist["partial"])
        self.assertTrue(hist["moves"])
        text = history.historyText(hist)
        self.assertTrue(text.startswith("flipgame 對局紀錄 v1"))
        parsed = history.parseHistory(text)
        self.assertEqual(parsed["moves"], hist["moves"])
        states, final = history.replayHistory(parsed)
        self.assertEqual(final["status"], "finished")
        self.assertEqual(final["winner"], state["winner"])
        self.assertEqual(len(states), len(hist["moves"]) + 1)
        ev = history.evaluateMove(states[0], parsed["moves"][0])
        self.assertIn("best", ev)
        self.assertGreaterEqual(ev["loss"], 0)
        lines = history.reviewLines(parsed)
        self.assertEqual(len(lines), len(hist["moves"]) + 12)
        self.assertTrue(any("評等統計" in line for line in lines))
        self.assertTrue(any("勝率變動" in line for line in lines))
        self.assertTrue(any("總評" in line for line in lines))
        with self.assertRaises(ValueError):
            history.parseHistory("hello")


class TuiTest(unittest.TestCase):
    def makeTui(self, keys=()):
        class FakeScreen:
            def __init__(self):
                self.keys = list(keys)
                self.texts = []

            def getmaxyx(self):
                return 24, 80

            def addstr(self, y, x, text, attr=0):
                self.texts.append(text)

            def erase(self):
                pass

            def refresh(self):
                pass

            def timeout(self, ms):
                pass

            def keypad(self, enabled):
                pass

            def move(self, y, x):
                pass

            def get_wch(self):
                return self.keys.pop(0)

        fakeCurses = types.SimpleNamespace(
            error=type("FakeCursesError", (Exception,), {}),
            A_BOLD=1, A_DIM=2, A_REVERSE=4,
            KEY_UP=259, KEY_DOWN=258, KEY_LEFT=260, KEY_RIGHT=261,
            KEY_ENTER=343, KEY_BACKSPACE=263,
            color_pair=lambda pair: pair << 8,
            curs_set=lambda visibility: None,
        )
        screen = FakeScreen()
        return main.FlipTui(screen, fakeCurses), screen

    def testVersionUnifiedWithApp(self):
        self.assertEqual(main.__version__, "0.7.2")
        with mock.patch("sys.stdout", io.StringIO()) as out, self.assertRaises(SystemExit) as caught:
            main.parseArgs(["--version"])
        self.assertEqual(caught.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), "flipgame 0.7.2")

    def testTextFlagAndTtyDetection(self):
        self.assertTrue(main.parseArgs(["--text"]).text)
        tty = mock.Mock()
        tty.isatty.return_value = True
        tty.fileno.return_value = 1
        with mock.patch.object(main.sys, "stdin", tty), mock.patch.object(main.sys, "stdout", tty), \
                mock.patch.dict(os.environ, {"TERM": "xterm"}), \
                mock.patch.object(main, "cursesAvailable", return_value=True):
            self.assertTrue(main.useTui(main.parseArgs([])))
            self.assertFalse(main.useTui(main.parseArgs(["--text"])))
        with mock.patch.object(main.sys, "stdout", io.StringIO()):
            self.assertFalse(main.useTui(main.parseArgs([])))

    def testTextWidthWrapAndCursor(self):
        self.assertEqual(main.textWidth("翻牌A"), 5)
        self.assertEqual(main.wrapText("翻牌桌遊", 4), ["翻牌", "桌遊"])
        self.assertEqual(main.moveCursor(5, "up"), 1)
        self.assertEqual(main.moveCursor(5, "down"), 9)
        self.assertEqual(main.moveCursor(0, "left"), 3)
        self.assertEqual(main.moveCursor(15, "right"), 12)
        gm, _ = main.startSolo("我", 2)
        state = gm.get_state()
        state["board"][0] = {"side": 0, "king": False}
        self.assertEqual(main.firstEmptyIndex(state, 0), 1)

    def testMenuAndTextInput(self):
        tui, _ = self.makeTui(["j", "\n"])
        self.assertEqual(tui.menu("選單", ["甲", "乙"]), 1)
        tui, _ = self.makeTui(["小", "明", "\n"])
        self.assertEqual(tui.textInput("暱稱", "暱稱："), "小明")
        tui, screen = self.makeTui(["a", "b", "\n"])
        self.assertEqual(tui.textInput("房間", "密語：", secret=True), "ab")
        self.assertNotIn("密語：ab", "".join(screen.texts))

    def testDrawGameRendersBoardAndPlayers(self):
        gm, names = main.startSolo("我", 2)
        state = gm.get_state()
        state["turn_index"] = state["players"].index("我")
        tui, screen = self.makeTui()
        tui.drawGame(gm, state, "我", "單人模式", 5, 1, [(5, 1)], "")
        rendered = "".join(screen.texts)
        self.assertIn("單人模式", rendered)
        self.assertIn("我", rendered)
        self.assertIn("NPC", rendered)
        self.assertIn("B2 白□", rendered)
        self.assertIn("Enter 選定王牌", rendered)

    def testPrevCacheUpdateTransitions(self):
        gm, _ = main.startSolo("我", 2)
        state = gm.get_state()
        cache = main.prevCacheUpdate(None, state)
        self.assertIsNone(cache["prev"])
        setupPlayer = main.currentPlayer(state)
        gm.place_king_setup(state, setupPlayer, ["A1 0", "B2 1"])
        cache = main.prevCacheUpdate(cache, state)
        self.assertEqual(cache["prev"], [None] * 16)
        kingsBoard = main.cloneBoard(state["board"])
        gm.play_turn(state, main.currentPlayer(state), "C3 0")
        cache = main.prevCacheUpdate(cache, state)
        self.assertEqual(cache["prev"], kingsBoard)
        same = main.prevCacheUpdate(cache, state)
        self.assertEqual(same["prev"], kingsBoard)
        state["moves"] += 2
        state["board"][15] = {"side": 1, "king": False}
        self.assertIsNone(main.prevCacheUpdate(cache, state)["prev"])
        finished = {**state, "status": "finished"}
        cache = main.prevCacheUpdate(None, finished)
        reset = {**state, "status": "setup", "moves": 0, "board": [None] * 16}
        self.assertIsNone(main.prevCacheUpdate(cache, reset)["prev"])

    def testPrevCacheSaveLoad(self):
        cache = {"prev": [None] * 16, "last": [None] * 16, "moves": 0, "status": "setup"}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp}):
            main.savePrevCache("roomkey", cache)
            self.assertEqual(main.loadPrevCache("roomkey"), cache)
            self.assertIsNone(main.loadPrevCache("other"))
            self.assertTrue(os.path.exists(os.path.join(tmp, "flipgame", "prev-board.json")))

    def testDrawGameViewPrevBoard(self):
        gm, _ = main.startSolo("我", 2)
        state = gm.get_state()
        state["board"][0] = {"side": 0, "king": True}
        prevBoard = [None] * 16
        prevBoard[5] = {"side": 1, "king": True}
        tui, screen = self.makeTui()
        tui.drawGame(gm, state, "我", "單人模式", 5, 1, [], "", prevBoard)
        rendered = "".join(screen.texts)
        self.assertIn("上一步版面（唯讀）", rendered)
        self.assertIn("B2(白)", rendered)
        self.assertIn("p／Esc／q 返回目前版面", rendered)


class SoloModeTest(unittest.TestCase):
    def runSolo(self, total, level, humanCommands=None, finishes=("q",), seed=0):
        rng = random.Random(seed)
        gm, names = main.startSolo("我", total)
        asked = []
        finishAnswers = list(finishes)

        def ask(prompt):
            asked.append(prompt)
            state = gm.get_state()
            if "'r'" in prompt:
                return finishAnswers.pop(0)
            if humanCommands and prompt == "指令: ":
                return humanCommands.pop(0)
            if "請選擇一條拿走" in prompt:
                return "1"
            if prompt.startswith("王牌"):
                return "A1 0" if prompt == "王牌 1: " else "B2 1"
            empties = [i for i, c in enumerate(state["board"]) if c is None]
            return f"{main.index_to_coords(rng.choice(empties))} {rng.randrange(2)}"

        pauses = []
        with mock.patch.object(main, "drawFrame"), mock.patch("sys.stdout", io.StringIO()) as out:
            main.soloLoop(gm, "我", names, level, ask=ask, pause=pauses.append)
        return gm, asked, pauses, out.getvalue()

    def testGameFinishesWithEveryLevel(self):
        for level in npc.LEVELS:
            gm, _, _, _ = self.runSolo(2, level)
            self.assertEqual(gm.get_state()["status"], "finished", level)

    def testGameFinishesWithThreeAndFourPlayers(self):
        for total in (3, 4):
            for seed in range(3):
                gm, _, _, _ = self.runSolo(total, "normal", seed=seed)
                self.assertEqual(gm.get_state()["status"], "finished", (total, seed))

    def testNpcWaitsBeforeActing(self):
        _, _, pauses, _ = self.runSolo(2, "normal")
        self.assertTrue(pauses)
        self.assertTrue(all(0.4 <= p <= 0.8 for p in pauses))

    def testInvalidHumanCommandShowsErrorAndContinues(self):
        gm, _, pauses, out = self.runSolo(2, "normal", humanCommands=["zz"])
        self.assertIn("錯誤", out)
        self.assertIn(2, pauses)
        self.assertEqual(gm.get_state()["status"], "finished")

    def testRestartThenQuit(self):
        gm, asked, _, _ = self.runSolo(2, "normal", finishes=("r", "q"))
        self.assertEqual(sum("'r'" in a for a in asked), 2)
        self.assertEqual(gm.get_state()["status"], "finished")

    def testRenderShowsSoloLabel(self):
        gm, _ = main.startSolo("我", 2)
        self.assertIn("單人模式 | 狀態", gm.render_board(gm.get_state()))
        self.assertNotIn("密語", gm.render_board(gm.get_state()))

    def testNpcNames(self):
        self.assertEqual(main.npcNames("我", 1), ["NPC"])
        self.assertEqual(main.npcNames("我", 3), ["NPC1", "NPC2", "NPC3"])
        self.assertEqual(main.npcNames("NPC", 1), ["NPC*"])

    def testAskOptions(self):
        answers = iter(["2", "4"])
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(main.askSoloOptions(lambda _: next(answers)), (2, "expert"))
            answers = iter(["3", "4"])
            self.assertEqual(main.askSoloOptions(lambda _: next(answers)), (3, "expert"))
            self.assertEqual(main.askSoloOptions(lambda _: "x"), (2, "normal"))
            answers = iter(["9", "3"])
            self.assertEqual(main.askSoloOptions(lambda _: next(answers)), (4, "hard"))

    def testMemoryDbStoresCopies(self):
        db = main.MemoryDB()
        value = {"a": [1]}
        db.set("k", value)
        value["a"].append(2)
        self.assertEqual(db.get("k"), {"a": [1]})
        db.get("k")["a"].append(3)
        self.assertEqual(db.get("k"), {"a": [1]})
        self.assertIsNone(db.get("missing"))

    def testLobbyChoiceThreeIsSolo(self):
        with mock.patch("builtins.input", return_value="3"), mock.patch("sys.stdout", io.StringIO()):
            self.assertIs(main.lobby(None, "x"), main.SOLO_CHOICE)

    def testSoloFlagSkipsDatabase(self):
        self.assertTrue(main.parseArgs(["--solo"]).solo)
        self.assertFalse(main.parseArgs([]).solo)
        with mock.patch.object(main, "buildDb", side_effect=AssertionError), \
                mock.patch.object(main, "askName", return_value="我"), \
                mock.patch.object(main, "runSolo") as run, \
                mock.patch.object(main, "clearScreen"), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(main.main(["--solo"]), 0)
        run.assert_called_once_with("我")

    def testLobbySoloLaunchesFromOnlineMenu(self):
        path = os.path.join(tempfile.mkdtemp(), "db.json")
        with mock.patch.object(main, "runSolo") as run, mock.patch.object(main, "clearScreen"), \
                mock.patch("builtins.input", side_effect=["小明", "3"]), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(main.main(["--local", path]), 0)
        run.assert_called_once_with("小明")


if __name__ == "__main__":
    unittest.main()

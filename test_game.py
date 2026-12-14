import os
import tempfile
import unittest
from unittest import mock

from flipgame import cli as main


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
        self.assertIn("觸發連線", s["msg"])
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

    def testCloudBadJson(self):
        class R:
            def raise_for_status(self):
                pass

            def json(self):
                raise ValueError

        fake = mock.Mock()
        fake.RequestException = Exception
        fake.request.return_value = R()
        db = main.CloudDB.__new__(main.CloudDB)
        db.requests, db.url = fake, "u"
        with self.assertRaises(main.DBError):
            db.ping()


if __name__ == "__main__":
    unittest.main()

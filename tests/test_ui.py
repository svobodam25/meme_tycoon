"""Headless rendering and input integration checks."""
import os
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pygame
from main import Game
from game_state import LOCATIONS


class InterfaceTests(unittest.TestCase):
    def test_achievement_pages_leaderboards_and_new_colors_render(self):
        with tempfile.TemporaryDirectory() as directory:
            game = Game(Path(directory)/'save.json', smoke=True)
            try:
                game.view = 'menu'
                game.tab = 'Úspěchy'
                for page in range(3):
                    game.achievement_page = page
                    game.draw()
                    self.assertEqual(game.achievement_page, page)
                game.state.gain(1_000_000)
                game.ascend()
                game.view = 'menu'
                game.tab = 'Žebříčky'
                game.draw()
                self.assertEqual(game.state.leaderboard('earned')[0]['era'], 1)
                from game_state import BRAINROTS
                for b in BRAINROTS:
                    game.character(600, 400, b.shape, b.color)
            finally:
                pygame.quit()

    def test_shop_purchase_button(self):
        with tempfile.TemporaryDirectory() as directory:
            game = Game(Path(directory)/"save.json", smoke=True)
            try:
                game.state.capture(0)
                game.state.deposit()
                game.state.coins = 100
                game.view = "menu"
                game.tab = "Obchod"
                game.draw()
                with patch.object(game, "mouse", return_value=(120, 330)):
                    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))
                self.assertEqual(game.state.levels[0], [1, 1])
                self.assertEqual(game.state.coins, 0)
                game.draw()
                self.assertFalse(any(rect.collidepoint((120, 330)) for rect, _ in game.buttons))
            finally:
                pygame.quit()

    def test_menu_upgrades_only_selected_individual(self):
        with tempfile.TemporaryDirectory() as directory:
            game=Game(Path(directory)/"save.json",smoke=True)
            game.state.coins = 1000
            try:
                for _ in range(2):
                    game.state.capture(0)
                    game.state.deposit()
                game.world.interact(game)
                game.location=0
                game.draw()
                game.handle_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_e,mod=0))
                with patch.object(game,"mouse",return_value=(230,300)):
                    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1))
                self.assertEqual(game.inventory.selected,(0,1))
                game.draw()
                with patch.object(game,"mouse",return_value=(1000,685)):
                    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1))
                self.assertEqual(game.state.levels[0],[1,2])
                self.assertEqual(game.state.coins,820)
                self.assertEqual(game.state.owned[0],2)
                self.assertTrue(hasattr(game,"buy"))
            finally:
                pygame.quit()

    def test_screens_actions_and_resize(self):
        with tempfile.TemporaryDirectory() as directory:
            game = Game(Path(directory)/"save.json", smoke=True)
            game.state.coins = 1000
            self.assertIn("Meme Tycoon", pygame.display.get_caption()[0])
            try:
                game.world.interact(game)
                self.assertEqual(game.view, "menu")
                game.state.capture(0)
                game.state.deposit()
                game.draw()
                with patch.object(game, "mouse", return_value=(1000, 685)):
                    action = next(action for rect, action in game.buttons if rect.collidepoint(game.mouse()))
                    action()
                self.assertEqual(game.state.owned[0], 1)
                self.assertEqual(game.state.levels[0], [2])
                game.state.gain(4_000_000)
                game.state.coins=1e15
                for _ in range(7):
                    game.unlock()
                for location in range(len(LOCATIONS)):
                    game.location = location
                    for tab in ("Inventář", "Úspěchy", "Prestige"):
                        game.tab = tab
                        game.draw()
                game.modal = True
                game.draw()
                self.assertEqual(len(game.buttons), 2)
                game.ascend()
                self.assertEqual(game.state.prestige, 1)
                self.assertTrue(game.path.exists())
                game.window = pygame.display.set_mode((800, 600), pygame.RESIZABLE)
                game.draw()
                self.assertGreater(game.viewport()[0], 0)
            finally:
                pygame.quit()

    def test_unreadable_save_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"save.json"
            path.write_text("broken")
            game = Game(path, smoke=True)
            try:
                self.assertFalse(game.save_enabled)
                game.save()
                self.assertEqual(path.read_text(), "broken")
                game.draw()
            finally:
                pygame.quit()


class TutorialTests(unittest.TestCase):
    def test_tutorial_shows_for_new_player_and_is_remembered(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"save.json"
            game = Game(path)
            try:
                from main import TUTORIAL
                self.assertEqual(game.tutorial, 0)
                game.draw()
                game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e, mod=0))
                self.assertEqual(game.view, "world")
                for step in range(len(TUTORIAL)):
                    self.assertEqual(game.tutorial, step)
                    game.draw()
                    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0))
                self.assertIsNone(game.tutorial)
                self.assertTrue(game.state.tutorial_done)
                game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F1, mod=0))
                self.assertEqual(game.tutorial, 0)
                game.draw()
                with patch.object(game, "mouse", return_value=(640, 615)):
                    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))
                self.assertIsNone(game.tutorial)
            finally:
                pygame.quit()
            game = Game(path)
            try:
                self.assertIsNone(game.tutorial)
            finally:
                pygame.quit()

    def test_old_save_without_flag_skips_tutorial(self):
        import json
        from game_state import GameState
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"save.json"
            GameState().save(path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertFalse(data["tutorial_done"])
            del data["tutorial_done"]
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertTrue(GameState.load(path)[0].tutorial_done)
            data["tutorial_done"] = 1
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                GameState.load(path)

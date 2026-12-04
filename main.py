"""Meme Tycoon — a small, self-contained Pygame idle tycoon."""
import argparse
import math
import os
from pathlib import Path
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

from game_state import ACHIEVEMENTS, BRAINROTS, LOCATIONS, GameState, save_path
from world import World, THEMES, draw_guard
from inventory import Inventory
from sprites import render_character

W, H = 1280, 820
BG = "#10151e"
PANEL = "#1b2330"
INK = "#f0f3eb"
MUTED = "#98a5b7"
LIME = "#d3f878"
TUTORIAL = (
    ("Vítej v Meme Tycoonu!", ("Postav co největší Brainrot impérium.",
                               "Chytáš meme postavičky, nosíš je domů",
                               "a ony ti samy vydělávají Coins.",
                               "Začínáš se 100 Coins na vlastním pozemku.")),
    ("Pohyb po mapě", ("WASD nebo šipky pohybují hráčem.",
                       "Z pozemku vyjdi severním vchodem nahoru.",
                       "Vpravo nahoře je minimapa, bílá tečka jsi ty.")),
    ("Chytání Brainrotů", ("Přistup k divokému Brainrotovi.",
                           "Podrž E 1,4 sekundy a nehýbej se.",
                           "Chytání je zdarma, ale uneseš jen jednoho.")),
    ("Pozor na Strážce!", ("Jakmile Brainrota chytíš, vyrazí za tebou",
                           "Strážce Brainrotů. Je o kousek pomalejší,",
                           "ale prochází stromy i domy.",
                           "Když tě chytí, úlovek uteče zpátky.",
                           "Utíkej rovnou domů a nenaraz do překážek!")),
    ("Doma se vydělává", ("Na pozemku se úlovek přidá do sbírky",
                          "a začne vydělávat Coins každou sekundu.",
                          "E na pozemku otevře správu: vylepšení,",
                          "obchod, úspěchy, prestige a žebříčky.")),
    ("Nové oblasti", ("Na severu čekají zamčené brány.",
                      "Stoupni si k bráně a stiskni E: za Coins",
                      "odemkneš oblast se vzácnějšími Brainroty.",
                      "Návod znovu otevřeš klávesou F1.")),
)


def compact(value):
    for divisor, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "k")):
        if value >= divisor:
            return f"{value / divisor:.2f}".rstrip("0").rstrip(".") + suffix
    return f"{value:,.0f}".replace(",", " ")


class Game:
    def __init__(self, path=None, smoke=False):
        pygame.init()
        pygame.display.set_caption("Meme Tycoon | Meme impérium")
        self.window = pygame.display.set_mode((W, H), pygame.RESIZABLE)
        self.surface = pygame.Surface((W, H))
        self.clock = pygame.time.Clock()
        self.fonts = {}
        self.path = Path(path) if path else save_path()
        self.smoke = smoke
        self.notice = "Vítej doma! Vydej se na sever, chyť Brainrota a dones ho na pozemek."
        self.notice_until = time.monotonic() + 8
        self.save_enabled = True
        try:
            self.state, offline = GameState.load(self.path)
            if offline:
                self.notice = f"Vítej zpět! Tvá parta mezitím vydělala {compact(offline)} Coins (max. 8 h)."
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            self.state = GameState()
            # Never silently overwrite an unreadable save.
            self.save_enabled = False
            self.notice = "Uloženou hru nelze načíst. Hraješ bez ukládání; původní soubor zůstává zachován."
        self.tab = "Inventář"
        self.inventory = Inventory()
        self.achievement_page = 0
        self.sprite_cache = {}
        self.location = self.state.location
        self.buttons = []
        self.modal = False
        self.pending_sale = None
        self.last_save = time.monotonic()
        self.sparks = []
        self.elapsed = 0
        self.view = "world"
        self.world = World(self.state.plot_level,self.state.base_slots)
        # New players see the tutorial first; smoke tests and headless checks skip it.
        self.tutorial = None if smoke or self.state.tutorial_done else 0

    def open_tutorial(self):
        self.modal = False
        self.tutorial = 0

    def tutorial_step(self, delta):
        step = self.tutorial+delta
        if step >= len(TUTORIAL):
            self.finish_tutorial()
        else:
            self.tutorial = max(0, step)

    def finish_tutorial(self):
        self.tutorial = None
        if not self.state.tutorial_done:
            self.state.tutorial_done = True
            self.save()

    def keycap(self, label, x, y, width=54, pressed=False):
        self.box((x-width//2,y-22,width,50),"#0f141c",11)
        self.box((x-width//2,y-27+3*pressed,width,48),"#e8ecdf" if not pressed else LIME,11)
        self.text(label,x,y-3+3*pressed,22,"#1b2330",True,True)

    def tutorial_picture(self, step, cx, cy):
        t = self.elapsed
        if step == 0:
            self.character(cx-60,cy-10,"log","#d7ad80",1.0,math.sin(t*2.5)*6)
            self.character(cx+65,cy+30,"shark","#75c5f0",.9,math.sin(t*2.5+1)*6)
            for n in range(5):
                y = cy+120-((t*40+n*36)%180)
                self.text("+1",cx-120+n*60,y,20,LIME,True,True)
        elif step == 1:
            pressed = int(t*2)%4
            self.keycap("W",cx,cy-20,pressed=pressed==0)
            for i,key in enumerate("ASD"):
                self.keycap(key,cx-62+i*62,cy+40,pressed=pressed==(3,2,1)[i])
            pygame.draw.polygon(self.surface,LIME,[(cx,cy-150),(cx-26,cy-112),(cx+26,cy-112)])
            self.text("SEVER",cx,cy-90,15,MUTED,True,True)
            self.text("nebo šipky",cx,cy+110,17,MUTED,center=True)
        elif step == 2:
            self.character(cx,cy-40,"shark","#75c5f0",1.0,math.sin(t*2)*4)
            pygame.draw.ellipse(self.surface,"#e0fa99",(cx-60,cy+40,120,34),3)
            progress = (t%2.2)/1.4
            self.box((cx-110,cy+95,220,12),"#3c534b",5)
            self.box((cx-110,cy+95,max(12,int(220*min(1,progress))),12),LIME,5)
            self.keycap("E",cx,cy+160,pressed=True)
            if progress >= 1:
                self.text("Chyceno!",cx,cy-140,22,LIME,True,True)
        elif step == 3:
            run = math.sin(t*1.6)*25
            draw_guard(self.surface,cx-70+run,cy+70,t,1.6)
            self.character(cx+85+run,cy+20,"log","#d7ad80",.7,math.sin(t*10)*4)
            for n in range(3):
                x = cx+50+run-((t*160+n*30)%50)
                pygame.draw.line(self.surface,"#ffb3b3",(x,cy-10+n*25),(x-25,cy-10+n*25),3)
            self.text("!",cx-70+run,cy-135,40,"#ff5a5a",True,True)
        elif step == 4:
            self.box((cx-90,cy-30,180,110),"#f1ddad",8)
            pygame.draw.polygon(self.surface,"#b97056",[(cx-110,cy-28),(cx,cy-110),(cx+110,cy-28)])
            self.box((cx-20,cy+15,40,65),"#4a675c",5)
            self.character(cx-100,cy+120,"log","#d7ad80",.6,math.sin(t*2.5)*4)
            self.character(cx+100,cy+120,"shark","#75c5f0",.6,math.sin(t*2.5+1)*4)
            for n in range(4):
                y = cy-60-((t*45+n*40)%160)
                self.text("+7 / s" if n%2 else "+1 / s",cx-60+n*40,y,17,LIME,True,True)
        else:
            self.box((cx-150,cy-14,300,28),"#4f6357",6)
            self.box((cx-60,cy-34,120,68),"#d3bb82",9)
            self.box((cx-18,cy-26,36,30),"#27323e",6)
            pygame.draw.arc(self.surface,"#27323e",(cx-14,cy-44,28,32),0,math.pi,5)
            self.keycap("E",cx,cy+100,pressed=int(t*2)%2==0)
            self.text("3 500 Coins",cx,cy-80,20,"#f6d890",True,True)

    def draw_tutorial(self):
        shade = pygame.Surface((W,H),pygame.SRCALPHA)
        shade.fill((5,10,18,200))
        self.surface.blit(shade,(0,0))
        self.buttons = []
        step = self.tutorial
        title, lines = TUTORIAL[step]
        self.box((170,120,940,560),"#0d1219",24)
        self.box((176,126,928,548),"#1d2735",22)
        self.box((200,150,330,500),"#2b3a4e",18)
        self.tutorial_picture(step,365,390)
        self.text(f"NÁVOD · {step+1} / {len(TUTORIAL)}",565,165,14,LIME,True)
        self.text(title,565,192,34,INK,True)
        for i,line in enumerate(lines):
            self.text(line,565,268+i*38,20,INK if i == 0 else "#c9d3df")
        for i in range(len(TUTORIAL)):
            pygame.draw.circle(self.surface,LIME if i == step else "#3d4b60",(578+i*24,520),7)
        self.text("Enter / → další · ← zpět · Esc přeskočit",565,545,15,MUTED)
        self.button("Přeskočit",(565,592,150,46),self.finish_tutorial)
        self.button("Zpět",(730,592,150,46),lambda:self.tutorial_step(-1),step > 0)
        last = step == len(TUTORIAL)-1
        self.button("Hrát!" if last else "Další",(895,592,185,46),lambda:self.tutorial_step(1),True,True)

    def text(self, text, x, y, size=18, color=INK, bold=False, center=False):
        key = (size, bold)
        if key not in self.fonts:
            self.fonts[key] = pygame.font.SysFont("segoeui,dejavusans,arial", size, bold)
        img = self.fonts[key].render(str(text), True, color)
        rect = img.get_rect(center=(x, y)) if center else img.get_rect(topleft=(x, y))
        self.surface.blit(img, rect)

    def box(self, rect, color=PANEL, radius=18, width=0):
        pygame.draw.rect(self.surface, color, rect, width, border_radius=radius)

    def button(self, text, rect, action, enabled=True, accent=False):
        rect = pygame.Rect(rect)
        hover = rect.collidepoint(self.mouse()) and not self.modal
        color = ("#e2ff9c" if hover else LIME) if accent and enabled else ("#344458" if hover and enabled else "#293547")
        self.box(rect, color, 10)
        self.text(text, rect.centerx, rect.centery, 16, "#17231c" if accent and enabled else (INK if enabled else "#6c7b90"), True, True)
        if enabled:
            self.buttons.append((rect, action))

    def mouse(self):
        x, y = pygame.mouse.get_pos()
        scale, ox, oy = self.viewport()
        return ((x - ox) / scale, (y - oy) / scale)

    def viewport(self):
        ww, wh = self.window.get_size()
        scale = min(ww / W, wh / H)
        return scale, (ww - W * scale) / 2, (wh - H * scale) / 2

    def notify(self, message):
        self.notice = message
        self.notice_until = time.monotonic() + 5

    def save(self):
        if not self.save_enabled:
            return False
        try:
            self.state.save(self.path)
            return True
        except OSError:
            self.notify("Uložení se nezdařilo. Zkontroluj volné místo a oprávnění ke složce.")
            return False

    def buy(self, index):
        if self.state.buy(index):
            self.save()
            self.notify(f"Koupen {BRAINROTS[index].name}. Chytání v přírodě je zdarma!")

    def shop(self):
        s = self.state
        self.text("OBCHOD · ZÍSKANÉ DRUHY",28,177,26,INK,True)
        self.text(f"Nákup stojí 4× základní hodnotu · Chytání je zdarma · Sloty {s.used_slots}/{s.capacity}",28,214,17,MUTED)
        for index, b in enumerate(BRAINROTS):
            x, y = 28 + (index % 4)*310, 250 + (index // 4)*124
            self.box((x,y,294,112))
            known = index in s.discovered
            self.inventory.name(self,b.name if known else "Neobjevený druh",x+12,y+8,270,16)
            if not known:
                label = "Nejdřív chyť a dones domů"
            elif b.location > s.location:
                label = "Odemkni původní lokaci"
            elif s.used_slots >= s.capacity:
                label = "Plný pozemek"
            else:
                label = f"Koupit · {compact(s.purchase_price(index))} Coins"
            self.button(label,(x+12,y+62,270,38),lambda i=index:self.buy(i),s.can_buy(index),True)

    def upgrade(self, index, unit):
        if self.state.upgrade(index, unit):
            self.notify(f"{BRAINROTS[index].name} #{unit+1}: level {self.state.levels[index][unit]}.")

    def expand_plot(self):
        if self.state.expand_plot():
            # Preserve exploration state while rebuilding only the home geometry.
            previous = self.world
            self.world = World(self.state.plot_level,self.state.base_slots)
            self.world.player = previous.player
            self.world.encounters = previous.encounters
            self.save()
            self.notify(f"Pozemek rozšířen! Kapacita je nyní {self.state.capacity} slotů.")

    def request_sale(self, species, unit):
        if self.state.sell_price(species,unit):
            self.pending_sale = (species,unit)
            self.modal = "sell"

    def confirm_sale(self):
        if self.pending_sale is not None:
            species,unit = self.pending_sale
            price = self.state.sell_price(species,unit)
            if self.state.sell(species,unit):
                self.inventory.selected = None
                self.inventory.clamp(self.state)
                self.save()
                self.notify(f"Brainrot prodán za {compact(price)} Coins. Slot je volný.")
        self.pending_sale = None
        self.modal = False

    def unlock(self):
        if self.state.unlock():
            self.location = self.state.location
            self.notify(f"Nová lokace: {LOCATIONS[self.location][0]}!")

    def tap(self):
        value = max(1, self.state.income * .05)
        self.state.gain(value)
        self.sparks.append([320, 455, "+" + compact(value), 1.0])

    def character(self, x, y, kind, color, size=1, bounce=0):
        # Supersampled, cached sprites give smooth outlines at all display sizes.
        key = (kind,color,round(size,3))
        if key not in self.sprite_cache:
            self.sprite_cache[key] = render_character(kind,color,size)
        sprite = self.sprite_cache[key]
        self.surface.blit(sprite,sprite.get_rect(center=(round(x),round(y+bounce))))

    def scene(self):
        s = self.state
        self.box((28, 177, 526, 422), THEMES[self.location][0])
        self.text("TVÉ IMPÉRIUM", 52, 197, 13, "#b5c9b7", True)
        self.text(LOCATIONS[self.location][0], 52, 221, 29, INK, True)
        # Skyline and a small cartoon world.
        for i in range(7):
            height = 42 + (i*31)%66
            self.box((48+i*70, 395-height, 51, height), "#40544d" if self.location == 0 else "#47415e", 5)
            for j in range(2):
                self.box((59+i*70+j*18, 409-height, 7, 10), "#78927a", 2)
        pygame.draw.ellipse(self.surface, "#547257", (45,360,494,200))
        pygame.draw.ellipse(self.surface, "#6f9062", (65,369,454,143))
        owned = [i for i,b in enumerate(BRAINROTS) if s.owned[i] and b.location == self.location]
        if owned:
            actors = [i for i in owned for _ in range(min(s.owned[i],3))][:6]
            for n,i in enumerate(actors):
                x = 120+(n%3)*157
                y = 369+(n//3)*85
                self.character(x,y,BRAINROTS[i].shape,BRAINROTS[i].color,.72,math.sin(self.elapsed*2.5+n)*5)
        else:
            self.character(295,390,"log","#d7ad80",1.15,math.sin(self.elapsed*2)*4)
            self.text("Tady začíná tvoje meme éra.", 292, 522, 17, INK, center=True)
        self.button("+ Rozjeď hype · klikni", (155,546,270,37), self.tap, accent=True)
        self.box((28,615,526,137))
        self.text("DALŠÍ ZASTÁVKA", 50,634,13,MUTED,True)
        if s.location < len(LOCATIONS)-1:
            name, cost = LOCATIONS[s.location+1]
            self.text(name,50,659,21,INK,True)
            self.text("Noví Brainroti, větší výdělky.",50,698,15,MUTED)
            self.button(f"Odemknout · {compact(cost)}",(313,684,218,43),self.unlock,s.coins>=cost,True)
        else:
            self.text("Vesmír ti leží u nohou.",50,662,24,INK,True)
            self.text("Další výzva? Prestige a ještě silnější parta.",50,704,16,MUTED)

    def milestones(self):
        self.text("Každé impérium má svůj příběh.",587,181,24,INK,True)
        self.text(f"Splněno {len(self.state.achievements)} / {len(ACHIEVEMENTS)}",587,219,16,LIME)
        pages = math.ceil(len(ACHIEVEMENTS)/6)
        self.achievement_page = max(0, min(pages-1, self.achievement_page))
        self.button("<",(1010,208,42,32),lambda:setattr(self,"achievement_page",self.achievement_page-1),self.achievement_page>0)
        self.text(f"{self.achievement_page+1}/{pages}",1073,213,16,MUTED)
        self.button(">",(1132,208,42,32),lambda:setattr(self,"achievement_page",self.achievement_page+1),self.achievement_page<pages-1)
        first = self.achievement_page*6
        for i in range(first, min(first+6,len(ACHIEVEMENTS))):
            title, detail = ACHIEVEMENTS[i]
            y = 257+(i-first)*80
            done = i in self.state.achievements
            self.box((580,y,672,69))
            self.box((598,y+17,36,36),LIME if done else "#344256",10)
            self.text("+" if done else "?",616,y+34,24,"#26332c" if done else MUTED,True,True)
            self.text(title,651,y+10,20,INK,True)
            self.text(detail,651,y+38,15,MUTED)

    def leaderboards(self):
        self.text("MÍSTNÍ ŽEBŘÍČKY · TVOJE ÉRY",28,181,28,INK,True)
        self.text("Dokončené éry se zapíšou při prestige. Aktuální éra se porovnává živě.",28,224,18,MUTED)
        for col,(metric,title,suffix) in enumerate((("earned","VÝDĚLEK ÉRY"," Coins"),
                                                   ("income","PRODUKCE PŘI PRESTIGE"," / s"),
                                                   ("collection","SBÍRKA PŘI PRESTIGE"," kusů"))):
            x = 28+col*414
            self.box((x,277,396,434))
            self.text(title,x+18,298,17,LIME,True)
            for rank,row in enumerate(self.state.leaderboard(metric),1):
                y = 352+(rank-1)*68
                active = row["era"] == self.state.prestige+1
                self.text(f"#{rank}  Éra {row['era']}"+(" · nyní" if active else ""),x+18,y,18,INK,True)
                self.text(compact(row[metric])+suffix,x+18,y+27,18,LIME if active else MUTED)
        self.text("Rekordy zůstávají po prestige. Žebříčky porovnávají tvé vlastní éry na tomto zařízení.",28,741,17,MUTED)

    def prestige_panel(self):
        s = self.state
        self.box((580,183,672,562))
        self.text("NOVÁ ÉRA",616,214,14,LIME,True)
        self.text("Začni znovu. Vydělávej víc.",616,253,30,INK,True)
        self.text("Prestige vymění postup za trvalý bonus k produkci.",616,309,18,MUTED)
        self.text("Resetuje Coins, postavičky, levely a lokace.",616,344,18,MUTED)
        self.text("Úspěchy, celkový výdělek i pozemek ti zůstávají.",616,376,18,MUTED)
        self.text(f"Násobitel produkce: {compact(s.multiplier)}×",616,436,25,LIME,True)
        self.text(f"Máš {compact(s.coins)} / cena {compact(s.prestige_price)} Coins",616,483,18)
        progress = min(1,s.coins/s.prestige_price)
        self.box((616,523,592,12),"#344256",6)
        if progress:
            self.box((616,523,max(12,int(592*progress)),12),LIME,6)
        self.text("Každé prestige: produkce 2× · další cena 4×",616,558,18,MUTED)
        self.button(f"Koupit prestige · {compact(s.prestige_price)} Coins",(616,623,592,54),lambda:setattr(self,"modal",True),s.prestige_reward>0,True)

    def ascend(self):
        if not self.state.ascend():
            return
        self.location = 0
        self.modal = False
        self.tab = "Inventář"
        self.inventory = Inventory()
        self.world = World(self.state.plot_level,self.state.base_slots)
        self.save()
        self.notify("Nová éra začíná! Tvůj trvalý bonus už je aktivní.")

    def draw(self):
        self.buttons = []
        self.surface.fill(BG)
        if self.view == "world":
            self.world.draw(self)
            if self.tutorial is not None:
                self.draw_tutorial()
            self.present()
            return
        self.box((28,28,46,46),LIME,14)
        self.text("M",51,50,29,"#1b3023",True,True)
        self.text("MEME",87,25,27,INK,True)
        self.text("T Y C O O N",88,58,13,MUTED,True)
        self.text("Z malého dvorku do celého vesmíru.",293,44,17,MUTED)
        for x,label,value,color in ((716,"COINS",compact(self.state.coins),LIME),(923,"ZA SEKUNDU",compact(self.state.income),INK),(1110,"PRESTIGE",f"{compact(self.state.multiplier)}×","#c0a2f1")):
            self.text(label,x,24,12,MUTED,True)
            self.text(value,x,47,29,color,True)
        pygame.draw.line(self.surface,"#2b3543",(28,94),(1252,94))
        if self.tab == "Inventář":
            self.text("SBÍRKA · VŠECHNY LOKACE",28,125,18,MUTED,True)
        else:
            self.button("<",(28,115,44,40),lambda:setattr(self,"location",self.location-1),self.location>0)
            self.text(f"{self.location+1:02} / {len(LOCATIONS)} · {LOCATIONS[self.location][0]}",291,135,18,INK,True,True)
            self.button(">",(510,115,44,40),lambda:setattr(self,"location",self.location+1),self.location<self.state.location)
        for i,tab in enumerate(("Inventář","Obchod","Úspěchy","Prestige","Žebříčky")):
            self.button(tab,(580+i*96,115,90,40),lambda tab=tab:setattr(self,"tab",tab),True,self.tab==tab)
        self.button("Zpět na mapu",(1070,115,182,40),self.close_menu)
        if self.tab == "Inventář":
            self.inventory.draw(self)
        elif self.tab == "Obchod":
            self.shop()
        elif self.tab == "Žebříčky":
            self.leaderboards()
        else:
            self.scene()
            {"Úspěchy":self.milestones,"Prestige":self.prestige_panel}[self.tab]()
        if not self.save_enabled:
            self.text("POZOR: Ukládání je vypnuté. Původní save nelze načíst; oprav ho nebo použij --save s jinou cestou.",29,782,14,LIME)
        elif time.monotonic()<self.notice_until:
            self.text(self.notice,29,782,14,LIME)
        else:
            self.text("Automatické uložení každých 15 s a při ukončení · Ctrl+S uložit · Esc zavřít dialog · F1 návod",29,782,14,MUTED)
        for x,y,text,life in self.sparks:
            self.text(text,x,y,24,LIME,True,True)
        if self.modal:
            shade=pygame.Surface((W,H),pygame.SRCALPHA)
            shade.fill((5,10,18,215))
            self.surface.blit(shade,(0,0))
            self.buttons=[]
            self.box((330,265,620,280),"#263143")
            if self.modal == "sell":
                species,unit = self.pending_sale
                self.text("Prodat tohoto Brainrota?",370,299,28,INK,True)
                self.text(f"{BRAINROTS[species].name} #{unit+1} · Lv {self.state.levels[species][unit]}",370,351,18,INK)
                self.text(f"Získáš {compact(self.state.sell_price(species,unit))} Coins a uvolníš 1 slot.",370,390,20,LIME)
                self.text("Postavička i její vylepšení budou odstraněny.",370,423,16,MUTED)
            else:
                self.text("Připraven na novou éru?",370,299,28,INK,True)
                self.text(f"Cena prestige: {compact(self.state.prestige_price)} Coins.",370,348,18,INK)
                self.text(f"Produkce bude {compact(min(1e100, self.state.multiplier*2))}×. Další cena 4×.",370,385,20,LIME)
                self.text("Coins se vrátí na 100; postavy, levely a lokace se resetují.",370,423,16,MUTED)
            self.button("Ještě ne",(370,463,240,48),lambda:setattr(self,"modal",False))
            self.button("Prodat" if self.modal == "sell" else "Začít novou éru",(630,463,280,48),self.confirm_sale if self.modal == "sell" else self.ascend,True,True)
        if self.tutorial is not None:
            self.draw_tutorial()
        self.present()

    def present(self):
        scale,ox,oy=self.viewport()
        self.window.fill("#090d13")
        image=pygame.transform.smoothscale(self.surface,(max(1,int(W*scale)),max(1,int(H*scale))))
        self.window.blit(image,(int(ox),int(oy)))
        pygame.display.flip()

    def close_menu(self):
        self.modal = False
        self.view = "world"

    def handle_event(self, event):
        if self.tutorial is not None:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_RIGHT, pygame.K_d):
                    self.tutorial_step(1)
                elif event.key in (pygame.K_LEFT, pygame.K_a):
                    self.tutorial_step(-1)
                elif event.key in (pygame.K_ESCAPE, pygame.K_F1):
                    self.finish_tutorial()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for rect,action in reversed(self.buttons):
                    if rect.collidepoint(self.mouse()):
                        action()
                        break
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F1:
            self.open_tutorial()
            return
        if self.view == "menu" and self.tab == "Inventář" and not self.modal:
            self.inventory.handle_event(self,event)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.modal:
                    self.modal = False
                elif self.view == "menu":
                    self.close_menu()
            elif event.key == pygame.K_e and self.view == "world":
                self.world.interact(self)
            elif event.key == pygame.K_s and event.mod & pygame.KMOD_CTRL:
                if self.save():
                    self.notify("Hra uložena.")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect,action in reversed(self.buttons):
                if rect.collidepoint(self.mouse()):
                    action()
                    break

    def run(self, frames=0, screenshot=None):
        running=True
        count=0
        try:
            while running:
                dt=self.clock.tick(60)/1000
                self.elapsed+=dt
                self.state.tick(dt)
                self.sparks=[[x,y-35*dt,t,life-dt] for x,y,t,life in self.sparks if life>dt]
                if self.view == "world" and self.tutorial is None and pygame.key.get_focused():
                    keys = pygame.key.get_pressed()
                    control = keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]
                    direction = (int(keys[pygame.K_d] or keys[pygame.K_RIGHT])-int(keys[pygame.K_a] or keys[pygame.K_LEFT]),
                                 int((keys[pygame.K_s] and not control) or keys[pygame.K_DOWN])-int(keys[pygame.K_w] or keys[pygame.K_UP]))
                    self.world.update(dt, direction, keys[pygame.K_e], self)
                self.draw()
                for event in pygame.event.get():
                    if event.type==pygame.QUIT:
                        running=False
                    else:
                        self.handle_event(event)
                if time.monotonic()-self.last_save>=15:
                    self.save()
                    self.last_save=time.monotonic()
                count+=1
                if frames and count>=frames:
                    running=False
            if screenshot:
                pygame.image.save(self.surface,screenshot)
        finally:
            if not self.smoke:
                self.save()
            pygame.quit()


def main():
    parser=argparse.ArgumentParser(description="Meme Tycoon — idle tycoon")
    parser.add_argument("--save",type=Path,help="Vlastní cesta k uložené hře")
    parser.add_argument("--smoke-test",action="store_true",help="Vykreslí několik snímků bez uložení")
    parser.add_argument("--screenshot",type=Path,help="Uloží poslední snímek do PNG")
    args=parser.parse_args()
    Game(args.save,args.smoke_test).run(5 if args.smoke_test else 0,args.screenshot)


if __name__=="__main__":
    main()

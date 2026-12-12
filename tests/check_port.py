"""Offline contracts; requires lupa with its Lua 5.1 runtime. Not a game test."""
from pathlib import Path
from lupa.lua51 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / s.strip().replace('\\', '/') for s in
           (ROOT / 'LortiUIForever.toc').read_text().splitlines()
           if s.strip() and not s.startswith('#')]

MOCK = r'''
timers, events, messages = {}, {}, {}
combat = false
STANDARD_TEXT_FONT = 'font'
SlashCmdList = {}
C_AddOns = { IsAddOnLoaded = function() return false end }
C_Timer = { After = function(_, fn) table.insert(timers, fn) end }
function InCombatLockdown() return combat end
function GetBuildInfo() return '1.60.1', '69913', '', 16001 end
function print(text) table.insert(messages, text) end
function hooksecurefunc(object, method, hook)
    local original = object[method]
    object[method] = function(self, ...)
        local result = original(self, ...)
        hook(self, ...)
        return result
    end
    object.hooks = (object.hooks or 0) + 1
end
function object(kind, name)
    local o = { kind = kind, name = name, hooks = 0, regions = {} }
    function o:IsForbidden() return self.forbidden end
    function o:IsObjectType(t) return self.kind == t end
    function o:GetName() return self.name end
    function o:GetRegions() return unpack(self.regions) end
    function o:SetVertexColor(...) self.color = {...} end
    function o:SetTexture(t) self.texture = t end
    function o:SetAtlas(t) self.atlas = t end
    function o:SetTexCoord(...) self.coords = {...} end
    function o:SetPoint(...) self.point = {...} end
    function o:SetSize(w, h) self.width = w; self.height = h end
    function o:SetWidth(w) self.width = w end
    function o:SetHeight(h) self.height = h end
    function o:GetWidth() error('Secret width must not be read') end
    function o:GetHeight() error('Secret height must not be read') end
    function o:SetAllPoints(t) self.anchor = t end
    function o:SetAlpha(a) self.alpha = a end
    function o:SetDrawLayer(...) end
    function o:SetFont(...) self.font = {...} end
    function o:GetFrameLevel() return 3 end
    function o:SetFrameLevel(n) end
    function o:EnableMouse(b) end
    function o:SetBackdrop(t) self.backdrop = t end
    function o:SetBackdropBorderColor(...) end
    function o:CreateTexture() local t = object('Texture'); table.insert(self.regions, t); return t end
    function o:Show() end
    function o:Update() end
    function o:UpdateHotkeys() end
    function o:UpdateAuraButtons() end
    function o:GetNormalTexture() return self.normal end
    function o:GetPushedTexture() return self.pushed end
    function o:RegisterEvent(event) events[event] = events[event] or {}; table.insert(events[event], self) end
    function o:SetScript(event, fn) self[event] = fn end
    return o
end
function CreateFrame(kind, name, parent, template)
    assert(not combat or parent == nil, 'Child frame created during combat')
    local o = object(kind, name); o.parent = parent; o.template = template
    return o
end
function fire(event, ...)
    for _, frame in ipairs(events[event] or {}) do frame.OnEvent(frame, event, ...) end
end
function drain()
    local n = 0
    while #timers > 0 do n = n + 1; assert(n < 20, 'timer loop'); table.remove(timers, 1)() end
end
function setupObjects()
    PlayerFrame = { PlayerFrameContainer = { FrameTexture = object('Texture') } }
    ActionButton1 = object('Button', 'ActionButton1')
    ActionButton1.icon = object('Texture')
    ActionButton1.normal = object('Texture')
    ActionButton1.pushed = object('Texture')
    ActionButton1.TextOverlayContainer = { HotKey = object('FontString'), Count = object('FontString') }
    ActionButton1.Name = object('FontString')
    ActionButton1.Border = object('Texture')
    ActionButton1.cooldown = object('Cooldown')
    BuffFrame = object('Frame')
    local aura = object('Button')
    aura.Icon = object('Texture'); aura.Duration = object('FontString')
    aura.DebuffBorder = object('Texture')
    BuffFrame.auraFrames = { aura }
    TargetFrameBuff1 = setmetatable({ IsForbidden = function() return true end }, {
        __index = function() error('Forbidden object touched') end })
end
'''

def runtime(setup='', saved=''):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(MOCK + saved + setup)
    ns = lua.table()
    for path in SOURCES:
        assert path.is_file(), path
        lua.execute('return assert(loadstring(...))', path.read_text())('LortiUIForever', ns)
    lua.execute("fire('ADDON_LOADED', 'LortiUIForever'); fire('PLAYER_LOGIN'); drain()")
    return lua, ns

lua, ns = runtime()
assert ns.counts.textures == 0
for aura in (True, False):
    owner = lua.eval("object('Button')")
    edge, shadow = ns.Outline(owner, owner, aura)
    assert shadow.template is None and shadow.OnSizeChanged is None
    assert len(shadow.regions) == 8
    assert shadow.regions[1].width == (4 if aura else 5)
lua.execute("setupObjects(); fire('ADDON_LOADED', 'Blizzard_BuffFrame'); drain()")
assert ns.counts.buttons == 1 and ns.counts.auras == 1
lua.execute(r'''
assert(ActionButton1.normal.texture == 'Interface\\AddOns\\LortiUIForever\\textures\\gloss')
assert(ActionButton1.Name.alpha == 0 and ActionButton1.TextOverlayContainer.HotKey.alpha == 1)
assert(ActionButton1.Border.color == nil and ActionButton1.cooldown.point == nil)
assert(BuffFrame.auraFrames[1].DebuffBorder.color == nil)
local tex = PlayerFrame.PlayerFrameContainer.FrameTexture
local hooks = tex.hooks
tex:SetVertexColor(1, 1, 1); assert(tex.color[1] == 0.05)
for i = 1, 10 do fire('PLAYER_ENTERING_WORLD'); drain() end
assert(tex.hooks == hooks)
ActionButton1.normal:SetAtlas('reset'); assert(ActionButton1.normal.texture:find('gloss'))
''')
assert ns.counts.buttons == 1 and ns.counts.auras == 1
lua.execute('''
combat = true
ActionButton2 = object('Button', 'ActionButton2')
ActionButton2.icon = object('Texture'); ActionButton2.normal = object('Texture')
fire('SPELLS_CHANGED'); drain()
assert(ActionButton2.normal.texture == nil)
combat = false; fire('PLAYER_REGEN_ENABLED'); drain()
assert(ActionButton2.normal.texture ~= nil)
SlashCmdList.LORTIUIFOREVER('off'); assert(not LortiUIForeverDB.enabled)
''')
lua, ns = runtime('setupObjects()', 'LortiUIForeverDB = {enabled=false}\n')
assert ns.counts.buttons == 0 and ns.counts.textures == 0
lua, ns = runtime('setupObjects()', 'LortiUIForeverDB = {buttons=false, hotkeys=false, macronames=true}\n')
assert ns.counts.buttons == 0 and ns.counts.auras == 1
lua, ns = runtime('setupObjects()', 'LortiUIForeverDB = {hotkeys=false, macronames=true}\n')
lua.execute('assert(ActionButton1.Name.alpha == 1 and ActionButton1.TextOverlayContainer.HotKey.alpha == 0)')
lua, ns = runtime('setupObjects(); C_AddOns.IsAddOnLoaded = function(n) return n == "Masque" end')
assert ns.counts.buttons == 0
lua, ns = runtime('setupObjects(); combat = true')
assert ns.counts.buttons == 0
lua.execute("combat = false; fire('PLAYER_REGEN_ENABLED'); drain()")
assert ns.counts.buttons == 1
lua, ns = runtime('setupObjects()', 'LortiUIForeverDB = "invalid"\n')
assert ns.counts.buttons == 1
lua.execute('''
local button = object('Button')
button.icon = object('Texture'); button.normal = object('Texture')
SpellFlyout = object('Frame')
SpellFlyout.buttonPool = { EnumerateActive = function()
    local done = false
    return function() if not done then done = true; return button end end
end }
fire('SPELLS_CHANGED'); drain()
assert(button.normal.texture ~= nil)
''')
assert ns.counts.buttons == 2
print('PASS: Lua 5.1 syntax and offline compatibility contracts (not a live-client test).')

# Bartender registry, artwork resets, ownership and deferred creation.
BT_SETUP = r'''
C_AddOns.IsAddOnLoaded = function(n) return n == "Bartender4" end
function makeBT(name)
    local b = object('Button', name)
    b.icon = object('Texture'); b.normal = object('Texture')
    b.HotKey = object('FontString'); b.Name = object('FontString')
    b.Border = object('Texture'); b.cooldown = object('Cooldown')
    function b:SetNormalTexture(t) self.normal:SetTexture(t) end
    function b:SetNormalAtlas(t) self.normal:SetAtlas(t) end
    _G[name] = b
    return b
end
registry = {}
lab = { GetAllButtons = function() return registry end }
function lab:CreateButton(id, name)
    local b = makeBT(name); registry[b] = true; return b
end
LibStub = function() return lab end
lab:CreateButton(1, 'BT4Button1')
lab:CreateButton(180, 'BT4Button180')
lab:CreateButton(2, 'OtherAddonButton2')
makeBT('BT4PetButton1')
'''
lua, ns = runtime(BT_SETUP)
assert ns.counts.buttons == 3
lua.execute(r'''
local b = BT4Button1
assert(b.normal.texture:find('gloss'))
assert(b.HotKey.alpha == nil and b.Name.alpha == nil and b.Name.font == nil)
assert(b.Border.color == nil and b.cooldown.point == nil and b.icon.coords == nil)
assert(OtherAddonButton2.normal.texture == nil)
b:SetNormalTexture('reset'); assert(b.normal.texture:find('gloss'))
b:SetNormalAtlas('reset'); assert(b.normal.texture:find('gloss'))
b.normal:SetTexCoord(.2,.8,.2,.8); assert(b.normal.coords[1] == 0)
b.normal:SetVertexColor(1,1,1); assert(b.normal.color[1] == .37)
local hooks = b.normal.hooks
for i = 1, 5 do fire('PLAYER_ENTERING_WORLD'); drain() end
assert(b.normal.hooks == hooks)
combat = true
lab:CreateButton(181, 'BT4Button181'); drain()
assert(BT4Button181.normal.texture == nil)
combat = false; fire('PLAYER_REGEN_ENABLED'); drain()
assert(BT4Button181.normal.texture:find('gloss'))
''')
assert ns.counts.buttons == 4
lua, ns = runtime(BT_SETUP, 'LortiUIForeverDB = {buttons=false}\n')
assert ns.counts.buttons == 0
lua, ns = runtime(BT_SETUP + '; C_AddOns.IsAddOnLoaded = function() return true end')
assert ns.counts.buttons == 0
lua, ns = runtime(BT_SETUP + '; LibStub = nil')
assert ns.counts.buttons == 2
print('PASS: Bartender discovery, reset hooks, text ownership, Masque and combat deferral.')

# Known UI artwork uses explicit decorative fields and handles Bartender art enabled later.
KNOWN_UI_SETUP = BT_SETUP + r'''
setupObjects()
BT4StanceButton1 = makeBT('BT4StanceButton1')
lab:CreateButton(1, 'BT4TotemButton1')
ForeverClassicUIBar = {
    pieces = { object('Texture') }, maxLevel = { object('Texture') },
    pageEdge = object('Texture'), leftCap = object('Texture'),
}
MinimapBackdrop = { fcui = { ring = object('Texture') } }
TargetFrame = { TargetFrameContainer = { fcui = { artFoot = object('Texture') } } }
local art = {}
function art:OnEnable() BlizzardArtLeftCap = object('Texture') end
Bartender4 = { GetModule = function(_, name) assert(name == 'BlizzardArt'); return art end }
function enableBartenderArt() art:OnEnable() end
'''
KNOWN_UI_CHECKS = r'''
assert(PlayerFrame.PlayerFrameContainer.FrameTexture.color[1] == 0.05)
assert(ActionButton1.normal.texture:find('gloss'))
assert(ForeverClassicUIBar.pieces[1].color[1] == 0.35)
assert(ForeverClassicUIBar.leftCap.color[1] == 0.35)
assert(MinimapBackdrop.fcui.ring.color[1] == 0.05)
assert(TargetFrame.TargetFrameContainer.fcui.artFoot.color[1] == 0.05)
assert(BT4StanceButton1.normal.texture:find('gloss'))
assert(BT4TotemButton1.normal.texture:find('gloss'))
assert(OtherAddonButton2.normal.texture == nil)
assert(BT4StanceButton1.Name.alpha == nil)
enableBartenderArt()
drain()
assert(BlizzardArtLeftCap.color[1] == 0.35)
'''
lua, ns = runtime(KNOWN_UI_SETUP)
lua.execute(KNOWN_UI_CHECKS)

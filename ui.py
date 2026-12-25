"""Kit de painéis: navegação, permissões, modais, confirmação e paginação."""
import uuid
import discord
from base import *
from icons import ico

def is_admin(i):
    if not i.guild: return False
    m, rid = i.user, cfg_id(i.guild.id, "admin_role")
    return m.guild_permissions.administrator or any(r.id == rid for r in m.roles)

async def reply(i, text, cor="aviso"):
    e = embed("Seja VIP", text, cor)
    if i.response.is_done(): await i.followup.send(embed=e, ephemeral=True)
    else: await i.response.send_message(embed=e, ephemeral=True)

async def oops(i, err):
    try:
        if isinstance(err, ValueError):
            return await reply(i, f"{err}", "erro")
        log_file.error("erro de interação", exc_info=err)
        await reply(i, "Algo deu errado. O erro foi registrado; reabra o painel.", "erro")
    except discord.HTTPException: pass

class Panel(discord.ui.View):
    def __init__(self, admin=False):
        super().__init__(timeout=840)
        self.admin, self.origin = admin, None

    async def interaction_check(self, i):
        if self.admin and not is_admin(i):
            await reply(i, "Você não tem mais permissão de administrador.", "erro"); return False
        return True

    async def on_error(self, i, err, item): await oops(i, err)

    async def on_timeout(self):
        if self.origin:
            try: await self.origin.edit_original_response(content="Painel expirado. Abra-o novamente.", embeds=[], view=None)
            except discord.HTTPException: pass

    def add(self, item, cb):
        async def run_cb(i):
            await cb(i, item)
            if i.extras.get("replaced"): self.stop()
        item.callback = run_cb
        self.add_item(item)
        return item

    def btn(self, label, cb, style="secondary", row=None, disabled=False, emoji=None):
        b = discord.ui.Button(label=label, style=getattr(discord.ButtonStyle, style), row=row, disabled=disabled,
                              emoji=emoji or None, custom_id=f"tmp:{uuid.uuid4().hex}")
        return self.add(b, lambda i, _: cb(i))

    def sel(self, cls, cb, placeholder, **kw):
        return self.add(cls(placeholder=placeholder, custom_id=f"tmp:{uuid.uuid4().hex}", **kw), cb)

    def nav(self, back=None):
        if back: self.btn("Voltar", go(back), row=4, emoji=ico("back"))
        async def close(i):
            self.stop()
            await i.response.defer()
            await i.delete_original_response()
        self.btn("Fechar", close, "danger", row=4)
        return self

# Uma "tela" é uma função tela(i) -> (embed | [embeds], Panel)
def _build(i, screen):
    e, v = screen(i)
    v.origin = i
    return (e if isinstance(e, list) else [e]), v

async def show(i, screen, notice=None):
    embeds, v = _build(i, screen)
    if i.response.is_done(): await i.edit_original_response(content=notice, embeds=embeds, view=v)
    else: await i.response.edit_message(content=notice, embeds=embeds, view=v)
    i.extras["replaced"] = True

async def open_panel(i, screen):
    embeds, v = _build(i, screen)
    await i.response.send_message(embeds=embeds, view=v, ephemeral=True)

def go(screen):
    async def cb(i): await show(i, screen)
    return cb

class Form(discord.ui.Modal):
    """fields: lista de (rótulo, valor_atual, opções de TextInput)."""
    def __init__(self, title, fields, handler, admin, view):
        super().__init__(title=title[:45], timeout=840)
        self.handler, self.admin, self.view = handler, admin, view
        self.inputs = []
        for label, default, kw in fields:
            kw = {"max_length": 100, **kw}
            t = discord.ui.TextInput(label=label[:45], default=str(default)[:kw["max_length"]] or None, **kw)
            self.inputs.append(t); self.add_item(t)

    async def on_submit(self, i):
        if self.admin and not is_admin(i):
            return await reply(i, "Sem permissão.", "erro")
        values = [t.value.strip() for t in self.inputs]
        if any(t.required and not v for t, v in zip(self.inputs, values)):
            raise ValueError("Campos obrigatórios não podem ficar vazios.")
        await self.handler(i, *values)
        if i.extras.get("replaced") and self.view: self.view.stop()

    async def on_error(self, i, err): await oops(i, err)

async def ask(i, title, fields, handler, admin=True, view=None):
    await i.response.send_modal(Form(title, fields, handler, admin, view))

def confirm(text, yes, back, admin=True):
    def screen(i):
        v = Panel(admin)
        async def ok(i):
            if v.is_finished(): return
            v.stop()  # impede duplo clique
            await i.response.defer()
            await yes(i)
        v.btn("Confirmar", ok, "danger")
        v.btn("Cancelar", go(back))
        return embed("Tem certeza?", text, "aviso"), v.nav(back)
    return screen

def paged(title, fetch, fmt, back, page=0, admin=True, cor="admin", extra=None, per=5):
    """fetch() relê o banco a cada abertura; extra(view) adiciona filtros."""
    def screen(i):
        items = fetch()
        total = max(1, (len(items) + per - 1) // per)
        p = min(page, total - 1)
        e = embed(f"{title} • pág. {p + 1}/{total}", "" if items else "_Nada por aqui._", cor)
        for it in items[p * per:p * per + per]:
            name, value = fmt(it)
            campo(e, name, value[:900])
        v = Panel(admin)
        v.btn("Anterior", go(paged(title, fetch, fmt, back, p - 1, admin, cor, extra, per)), disabled=p == 0, row=0, emoji=ico("prev"))
        v.btn("Próxima", go(paged(title, fetch, fmt, back, p + 1, admin, cor, extra, per)), disabled=p >= total - 1, row=0, emoji=ico("next"))
        if extra: extra(v)
        return e, v.nav(back)
    return screen

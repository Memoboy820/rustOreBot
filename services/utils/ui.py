from discord.ext import commands
import discord
from discord import app_commands
import asyncio















def create_view(Buttons: list[discord.ui.Button], **kwargs):
    class View(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=None)

            for key, value in kwargs.items():
                setattr(self, key, value)

            for Button in Buttons:
                self.add_item(Button)
    return View()

        
def create_modal(ModalTitle: str, items: list[discord.ui.TextInput], callback_func, custom_id: str | None = None,  **kwargs):
    class Modal(discord.ui.Modal):
        def __init__(self):
            super().__init__(title=ModalTitle, custom_id=custom_id)

            for key, value in kwargs.items():
                setattr(self, key, value)

            for item in items:
                self.add_item(item)


        async def on_submit(self, interaction: discord.Interaction):
            await callback_func(self, interaction)

    return Modal()
        


def create_button(label: str, callback_func, style: discord.ButtonStyle | None = discord.ButtonStyle.secondary, custom_id: str | None = None, **kwargs):
    class Button(discord.ui.Button):
        def __init__(self):
            super().__init__(label=label, style=style, custom_id=custom_id)

            for key, value in kwargs.items():
                setattr(self, key, value)
        
        async def callback(self, interaction: discord.Interaction):
            await callback_func(self, interaction)

    return Button()










import asyncio
import os

import discord
import validators
import yt_dlp
import ytmusicapi
from discord.ext import commands
from dotenv import load_dotenv
from yt_dlp.YoutubeDL import YoutubeDL
from ytmusicapi.ytmusic import YTMusic

load_dotenv()

sessions = {}


ydl_opts = {
    "format": "bestaudio/best",
    "noplaylist": True,  # On évite de charger toute une playlist par erreur
}

ffmpeg_options = {
    # Ces options empêchent la musique de couper au bout de 2 minutes si ta connexion a une micro-coupure
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",  # -vn = pas de vidéo, juste l'audio
}

ytdl = yt_dlp.YoutubeDL(ydl_opts)
yt = ytmusicapi.YTMusic()


def getMusicId(url: str):
    return yt.search(url, filter="songs")[0]["videoId"]


def isSession(id):
    for session in sessions:
        if session == id:
            return True

    return False


def clearQueue(id):
    if id in sessions:
        sessions.pop(id)


class YTSource(discord.PCMVolumeTransformer):
    def __init__(self, source, *, data, volume=0.5):
        super().__init__(source, volume)
        self.data = data

        self.url = data.get("url")
        self.title = data.get("title")

    @classmethod
    async def from_url(cls, url, *, loop=None):

        loop = loop or asyncio.get_event_loop()

        if validators.url(url):
            data = await loop.run_in_executor(
                None,
                lambda: ytdl.extract_info(url, download=False),
            )

        else:
            id = getMusicId(url)
            data = await loop.run_in_executor(
                None,
                lambda: ytdl.extract_info(
                    f"https://youtube.com/watch?v={id}",
                    download=False,
                ),
            )

        if data is None:
            raise TypeError("Impossible de recuperer les données")

        if "entries" in data:
            data = data["entries"][0]
            print(data["entries"][0])

        filename = data["url"]

        return cls(discord.FFmpegPCMAudio(filename, **ffmpeg_options), data=data)


class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def enqueue(self, ctx, url):
        id = ctx.guild.id
        print(sessions)

        if isSession(id):
            sessions[id].append(url)

        else:
            sessions[id] = [url]

    @commands.command()
    async def play(self, ctx, *, url):
        voice_channel = ctx.author.voice.channel
        self.enqueue(ctx, url)

        if ctx.voice_client is not None and ctx.voice_client.is_playing():
            await ctx.send(
                f"{yt.get_song(getMusicId(url))['videoDetails']['title']} de {yt.get_song(getMusicId(url))['videoDetails']['author']} ajouté à la file d'attente en position {len(sessions[ctx.guild.id])}"
            )

        if ctx.voice_client is None or not ctx.voice_client.is_playing():
            if ctx.voice_client is None:
                await voice_channel.connect()

            await self.play_music(ctx)

        print(sessions)

    async def play_music(self, ctx):

        if (
            ctx.voice_client is not None
            and ctx.guild.id in sessions
            and len(sessions[ctx.guild.id]) > 0
        ):
            url = sessions[ctx.guild.id].pop(0)
            player = await YTSource.from_url(url, loop=self.bot.loop)

            ctx.voice_client.play(
                player, after=lambda e: self.next_music(ctx), bitrate=512
            )

            await ctx.send(
                f"En cours: {player.title} de {yt.get_song(getMusicId(url))['videoDetails']['author']}"
            )
        else:
            return

    def next_music(self, ctx):
        self.bot.loop.create_task(self.play_music(ctx))

    @commands.command()
    async def stop(self, ctx):

        clearQueue(ctx.guild.id)

        # await ctx.voice_client.stop()
        await ctx.voice_client.disconnect()

        await ctx.send("Fin de la lecture !")
        print(sessions)

    @commands.command()
    async def skip(self, ctx):

        if len(sessions[ctx.guild.id]) > 0 and ctx.voice_client.is_playing():
            await ctx.voice_client.stop()

    @commands.command()
    async def pause(self, ctx):
        if ctx.voice_client is not None and ctx.voice_client.is_playing():
            await ctx.send("Lecture mise en pause")
            await ctx.voice_client.pause()

        else:
            await ctx.send("Aucun contenu en cours")

    @commands.command()
    async def resume(self, ctx):
        if ctx.voice_client is not None and ctx.voice_client.is_paused():
            await ctx.send("Reprise du contenu")

            await ctx.voice_client.resume()

    @commands.command()
    async def skipto(self, ctx, ind):

        if ctx.voice_client is None:
            await ctx.send("Le bot n'est pas connecté dans un salon")
            return

        elif ctx.video_client.is_playing() is False:
            await ctx.send("Aucun contenu n'est joué actuellement")
            return

        if len(sessions[ctx.guild.id]) < ind:
            await ctx.send("Indice trop élevé")
            return

        player = await YTSource.from_url(
            sessions[ctx.guild.id][ind], loop=self.bot.loop
        )

        ctx.voice_client.source(player)

    @commands.command()
    async def queue(self, ctx):
        if ctx.guild.id in sessions and len(sessions[ctx.guild.id]):
            queue = ""

            for i in range(len(sessions[ctx.guild.id])):
                queue += (
                    yt.get_song(getMusicId(sessions[ctx.guild.id][i]))["videoDetails"][
                        "title"
                    ]
                    + " de "
                    + yt.get_song(getMusicId(sessions[ctx.guild.id][i]))[
                        "videoDetails"
                    ]["author"]
                    + " en position "
                    + str(i)
                    + "\n"
                )

            await ctx.send(queue)

        else:
            await ctx.send("La file d'attente est vide !")


intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned_or("!"),
    description="Relatively simple music bot example",
    intents=intents,
)


@bot.event
async def on_ready():
    # Tell the type checker that User is filled up at this point
    assert bot.user is not None

    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print("------")


async def main():
    async with bot:
        await bot.add_cog(Music(bot))
        token = os.getenv("DISCORD_TOKEN")
        await bot.start(token)


asyncio.run(main())

import discord
import os
import requests
from discord.ext import commands, tasks
import aiomysql
from dotenv import load_dotenv
from datetime import datetime, timedelta


load_dotenv()

TOKEN = os.getenv('DISCORD_TOKEN')
TEBEX_SECRET = os.getenv('TEBEX_SECRET')
ADMIN_ROLE_IDS = [int(role_id) for role_id in os.getenv('ADMIN_ROLE_IDS').split(',')]

DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_NAME = os.getenv('DB_NAME', 'tebex_bot')

db_pool = None

bot = commands.Bot(command_prefix='/', intents=discord.Intents.all())

def is_admin(ctx):
    return any(role.id in ADMIN_ROLE_IDS for role in ctx.author.roles)

@bot.slash_command(name='verify', description='Get payment info from Transaction ID')
@commands.check(is_admin)
async def kakunin(ctx, transaction_id: discord.Option(str, "Transaction ID")):
    url = f'https://plugin.tebex.io/payments/{transaction_id}'
    key = {'X-Tebex-Secret': TEBEX_SECRET}
    response = requests.get(url, headers=key)

    if response.status_code == 200:
        data = response.json()

        # Convert the date to UTC
        date_str = data['date']
        date_utc = datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S%z")
        date_utc_str = date_utc.strftime("%Y-%m-%d %H:%M:%S")

        embed = discord.Embed(
            title=f"🔍 Information for {transaction_id}",
            description="Here are the details of the transaction:",
            color=discord.Color.blue()
        )

        embed.add_field(name="💰 Price", value=data['amount'], inline=True)

        status = data['status']
        if status.lower() == 'complete':
            status_text = f"```🟢 {status}```"
        else:
            status_text = f"```🔴 {status}```"
        embed.add_field(name="📊 Status", value=status_text, inline=True)

        embed.add_field(name="📅 Date (UTC)", value=date_utc_str, inline=False)

        player_name = data['player']['name']
        embed.add_field(name="👤 Tebex Username", value=player_name, inline=False)

        package_names = ', '.join([package['name'] for package in data['packages']])
        embed.add_field(name="🎁 Package Name(s)", value=package_names, inline=False)

        embed.set_footer(
            text="Powered By NickyBoy",
            icon_url="https://i.imgur.com/QfmDKS6.png"
        )

        await ctx.respond(embed=embed)
    else:
        await ctx.respond('Failed to retrieve payment information.')


@bot.slash_command(name='products', description='list of produscts on the store')
@commands.check(is_admin)
async def products(ctx):
    url = 'https://plugin.tebex.io/packages'
    key = {'X-Tebex-Secret': TEBEX_SECRET}
    response = requests.get(url, headers=key)

    if response.status_code == 200:
        packages = response.json()
        embeds = []
        current_embed = None

        for index, package in enumerate(packages, start=1):
            if index % 25 == 1:
                if current_embed:
                    embeds.append(current_embed)
                current_embed = discord.Embed(title='Products', color=0XE16941, description='Here are the list of products on the store')

            package_name = package['name']
            package_price = package['price']
            package_category = package['category']['name']
            package_id = package['id']
            package_info = f"Price: {package_price}, ID: {package_id}, Category: {package_category}"
            current_embed.add_field(name=package_name, value=package_info, inline=False)

        if current_embed:
            embeds.append(current_embed)

        if embeds:
            for embed in embeds:
                await ctx.respond(embed=embed)
        else:
            await ctx.respond('No products found.')
    else:
        await ctx.respond('Failed to retrieve product information.')

@bot.slash_command(name='search', description='Get information from Tebex username')
@commands.check(is_admin)
async def search(ctx, tebex_id: discord.Option(str, "Tebex username")):
    url = f'https://plugin.tebex.io/user/{tebex_id}'
    key = {'X-Tebex-Secret': TEBEX_SECRET}
    response = requests.get(url, headers=key)

    if response.status_code == 200:
        data = response.json()
        embed = discord.Embed(title=f'🔍Player Information for {tebex_id}')
        embed.add_field(name='👤Username', value=data['player']['username'])
        embed.add_field(name='🔨Ban Count', value=data['banCount'])
        embed.add_field(name='💳Chargeback Rate', value=data['chargebackRate'])
        total_purchases = '\n'.join([f"{currency}: {amount}" for currency, amount in data['purchaseTotals'].items()])
        embed.add_field(name='💵Total Purchases', value=total_purchases)

        # Recent payment histories
        payments = data['payments'][:5]  # Limit to the 5 most recent payments
        payment_info = ""
        for payment in payments:
            txn_id = payment.get('txn_id', 'N/A')
            timestamp = payment.get('time', 0)
            price = payment.get('price', 'N/A')
            currency = payment.get('currency', 'N/A')
            status = payment.get('status', 'N/A')

            # Convert the Unix timestamp to a datetime object in UTC
            dt = datetime.utcfromtimestamp(timestamp)

            # Format the datetime as a string in UTC
            utc_time = dt.strftime("%Y-%m-%d %H:%M:%S")

            payment_info += f"Transaction ID: {txn_id}\nPrice: {price} {currency}\nStatus: {status}\nDate (UTC): {utc_time}\n\n"

        if payment_info:
            embed.add_field(name='Recent Payments', value=payment_info, inline=False)
        else:
            embed.add_field(name='Recent Payments', value='No recent payments found', inline=False)

        embed.set_footer(text="Powered By NickyBoy", icon_url="https://i.imgur.com/QfmDKS6.png")
        await ctx.respond(embed=embed)
    else:
        await ctx.respond('Failed to retrieve player information.')

@bot.slash_command(name='updateproduct', description='Update product information')
@commands.check(is_admin)
async def updateproduct(ctx, package_id: discord.Option(int, "product ID"), enabled: discord.Option(bool, "enabled / disabled"), name: discord.Option(str, "new product name"), price: discord.Option(float, "new price")):
    url = f'https://plugin.tebex.io/package/{package_id}'
    key = {'X-Tebex-Secret': TEBEX_SECRET}
    data = {
        'disabled': not enabled,
        'name': name,
        'price': price
    }
    response = requests.put(url, headers=key, json=data)

    if response.status_code == 204:
        status = 'enabled' if enabled else 'disabled'
        await ctx.respond(f'Package {package_id} has been updated. Status: {status}, Name: {name}, Price: {price}')
    else:
        await ctx.respond('Failed to update the package.')

@bot.slash_command(name='createurl', description='Create payment URL')
@commands.check(is_admin)
async def createurl(ctx, package_id: discord.Option(str, "product ID"), tebex_id: discord.Option(str, "Tebex username")):
    url = 'https://plugin.tebex.io/checkout'
    key = {'X-Tebex-Secret': TEBEX_SECRET}
    data = {
        'package_id': package_id,
        'username': tebex_id
    }
    response = requests.post(url, headers=key, json=data)

    if response.status_code == 201:
        checkout_data = response.json()
        checkout_url = checkout_data['url']
        expires_at = checkout_data['expires']

        # Convert ISO format to readable UTC format
        expires_at_dt = datetime.strptime(expires_at, "%Y-%m-%dT%H:%M:%SZ")
        readable_expires_at = expires_at_dt.strftime("%Y-%m-%d %H:%M")

        embed = discord.Embed(title='Checkout URL Created', color=discord.Color.green())
        embed.add_field(name='URL', value=checkout_url)
        embed.add_field(name='Expires At', value=readable_expires_at)
        embed.set_footer(text="Powered By NickyBoy", icon_url="https://i.imgur.com/QfmDKS6.png")
        await ctx.respond(embed=embed)
    else:
        await ctx.respond('Failed to create the checkout URL.')

@bot.slash_command(name='recentpayments', description='Recent payment information')
@commands.check(is_admin)
async def recentpayments(ctx):
    url = 'https://plugin.tebex.io/payments?paged=1'
    key = {'X-Tebex-Secret': TEBEX_SECRET}
    response = requests.get(url, headers=key)

    if response.status_code == 200:
        data = response.json()
        payments = data['data'][:25]  # Truncate the list to the first 25 payments

        embed = discord.Embed(title='Recent Payments', color=discord.Color.blue())

        payment_info = ""
        for index, payment in enumerate(payments, start=1):
            transaction_id = payment.get('id', 'N/A')  # Use 'N/A' as default if 'id' is not found
            timestamp = payment.get('date', 0)  # Use 0 as default if 'date' is not found
            amount = payment.get('amount', 'N/A')  # Use 'N/A' as default if 'amount' is not found
            currency = payment.get('currency', {}).get('iso_4217', 'N/A')  # Use 'N/A' as default if 'currency' or 'iso_4217' is not found
            status = payment.get('status', 'N/A')  # Use 'N/A' as default if 'status' is not found
            player_name = payment.get('player', {}).get('name', 'N/A')  # Use 'N/A' as default if 'player' or 'name' is not found

            # Convert the timestamp to a datetime object
            dt = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S%z")

            # Add 9 hours to convert from UTC to JST
            jst_dt = dt + timedelta(hours=-4)

            # Format the datetime as a string in JST
            jst_time = jst_dt.strftime("%Y-%m-%d %H:%M:%S")

            package_names = ', '.join([package.get('name', 'N/A') for package in payment.get('packages', [])])  # Use 'N/A' as default if 'packages' or 'name' is not found

            payment_info += f"**Transaction ID: {transaction_id}**\nPlayer: {player_name}\nAmount: {amount} {currency}\nPackage(s): {package_names}\nStatus: {status}\nDate (JST): {jst_time}\n\n"

            if index % 5 == 0 or index == len(payments):
                embed.add_field(name=f"Payments {index-4} to {index}", value=payment_info, inline=False)
                payment_info = ""

        embed.set_footer(text="Powered By NickyBoy", icon_url="https://i.imgur.com/QfmDKS6.png")
        await ctx.respond(embed=embed)
    else:
        await ctx.respond('Failed to retrieve recent payments.')
async def init_db():
    global db_pool
    db_pool = await aiomysql.create_pool(
        host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD, db=DB_NAME, autocommit=True
    )
    async with db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute('''
                CREATE TABLE IF NOT EXISTS activity_users (
                    user_id BIGINT PRIMARY KEY,
                    xp INT DEFAULT 0,
                    last_xp_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    max_reached_time TIMESTAMP NULL,
                    reminders_sent INT DEFAULT 0
                )
            ''')

class RewardButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Get a discount", style=discord.ButtonStyle.success, custom_id="claim_discount_btn")
    async def claim_discount(self, button: discord.ui.Button, interaction: discord.Interaction):
        # 1. Fetch user XP from DB
        async with db_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("SELECT * FROM activity_users WHERE user_id = %s", (interaction.user.id,))
                user_data = await cur.fetchone()

        if not user_data or user_data['xp'] < 20:
            await interaction.response.send_message("Tu neturi pakankamai sukauptos nuolaidos! (Minimaliai 1% - 20 XP)", ephemeral=True)
            return

        xp = user_data['xp']
        discount_percent = min(xp // 20, 50)

        await interaction.response.defer(ephemeral=True)

        url_cat = 'https://plugin.tebex.io/listing'
        key = {'X-Tebex-Secret': TEBEX_SECRET}
        cat_resp = requests.get(url_cat, headers=key)
        
        category_id = None
        if cat_resp.status_code == 200:
            categories = cat_resp.json().get('categories', [])
            for c in categories:
                if c['name'].lower() == 'resources':
                    category_id = c['id']
                    break

        if not category_id:
            await interaction.followup.send("Klaida: Nerasta 'Resources' kategorija parduotuvėje.", ephemeral=True)
            return

        coupon_code = os.urandom(4).hex().upper()
        url_coupon = 'https://plugin.tebex.io/coupons'
        coupon_data = {
            "code": coupon_code,
            "effective_on": "category",
            "categories": [category_id],
            "discount_type": "percentage",
            "discount_amount": discount_percent,
            "discount_percentage": discount_percent,
            "redeem_limit": 1,
            "expire_never": True,
            "basket_type": "both",
            "minimum": 0,
            "note": f"Activity reward for {interaction.user.name}"
        }
        resp = requests.post(url_coupon, headers=key, json=coupon_data)

        if resp.status_code in [200, 201]:
            try:
                await interaction.user.send(f"🎉 Sveikiname! Tavo sukaupta aktyvumo nuolaida yra **{discount_percent}%**.\nTavo Tebex kupono kodas (Taikoma 'Resources' kategorijai): `{coupon_code}`\nPanaudok jį mūsų parduotuvėje!")
            except discord.Forbidden:
                await interaction.followup.send("Klaida: Negaliu tau išsiųsti asmeninės žinutės (PM). Prašome įjungti DM nuo serverio narių ir bandyti dar kartą.", ephemeral=True)
                return

            async with db_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("UPDATE activity_users SET xp = 0, max_reached_time = NULL, reminders_sent = 0 WHERE user_id = %s", (interaction.user.id,))
            
            await interaction.followup.send(f"Kuponas sėkmingai išsiųstas tau į PM!", ephemeral=True)
        else:
            await interaction.followup.send("Įvyko klaida generuojant kuponą per Tebex API.", ephemeral=True)

@bot.event
async def on_ready():
    await init_db()
    bot.add_view(RewardButton())
    check_expired_discounts.start()
    print(f'Logged in as {bot.user}')

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    await bot.process_commands(message)

    async with db_pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM activity_users WHERE user_id = %s", (message.author.id,))
            user_data = await cur.fetchone()

            now = datetime.now()
            if not user_data:
                await cur.execute("INSERT INTO activity_users (user_id, xp, last_xp_time) VALUES (%s, 1, %s)", (message.author.id, now))
            else:
                last_time = user_data['last_xp_time']
                if (now - last_time).total_seconds() >= 60:
                    new_xp = user_data['xp'] + 1
                    
                    if user_data['xp'] < 1000 and new_xp >= 1000:
                        await cur.execute("UPDATE activity_users SET xp = %s, last_xp_time = %s, max_reached_time = %s, reminders_sent = 0 WHERE user_id = %s", (new_xp, now, now, message.author.id))
                    else:
                        new_xp = min(new_xp, 1000)
                        await cur.execute("UPDATE activity_users SET xp = %s, last_xp_time = %s WHERE user_id = %s", (new_xp, now, message.author.id))

@tasks.loop(hours=24)
async def check_expired_discounts():
    async with db_pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM activity_users WHERE max_reached_time IS NOT NULL")
            users = await cur.fetchall()

            now = datetime.now()
            for user in users:
                reached_time = user['max_reached_time']
                days_passed = (now - reached_time).days

                if days_passed >= 3:
                    await cur.execute("UPDATE activity_users SET xp = 0, max_reached_time = NULL, reminders_sent = 0 WHERE user_id = %s", (user['user_id'],))
                    member = bot.get_user(user['user_id'])
                    if member:
                        try:
                            await member.send("Tavo 50% nuolaida anuliuota, nes neatsiėmei jos per 3 dienas.")
                        except discord.Forbidden:
                            pass
                elif days_passed > user['reminders_sent']:
                    await cur.execute("UPDATE activity_users SET reminders_sent = %s WHERE user_id = %s", (days_passed, user['user_id']))
                    member = bot.get_user(user['user_id'])
                    if member:
                        try:
                            await member.send(f"⚠️ Priminimas! Tu turi sukaupęs maksimalią (50%) nuolaidą. Paskubėk ją atsiimti serveryje! Likęs laikas iki anuliavimo: {3 - days_passed} diena(-os).")
                        except discord.Forbidden:
                            pass

@check_expired_discounts.before_loop
async def before_check_expired_discounts():
    await bot.wait_until_ready()

@bot.slash_command(name='setup_reward', description='Spawn the discount reward embed with button')
@commands.check(is_admin)
async def setup_reward(ctx):
    embed = discord.Embed(
        title="Aktyvumo Nuolaida",
        description="Būk aktyvus serveryje ir gauk +1% nuolaidą už kiekvienus 20 XP (1 žinutė = 1 XP, cooldown 60s).\\nPaspausk mygtuką žemiau, kad gautum savo sukauptos nuolaidos kodą!",
        color=discord.Color.gold()
    )
    await ctx.respond("Sėkmingai sukurta žinutė su mygtuku.", ephemeral=True)
    await ctx.send(embed=embed, view=RewardButton())

@bot.slash_command(name='add_xp', description='Add XP to a user')
@commands.check(is_admin)
async def add_xp(ctx, user: discord.Option(discord.User, "The user"), amount: discord.Option(int, "Amount of XP")):
    async with db_pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM activity_users WHERE user_id = %s", (user.id,))
            user_data = await cur.fetchone()
            now = datetime.now()
            
            if not user_data:
                await cur.execute("INSERT INTO activity_users (user_id, xp, last_xp_time) VALUES (%s, %s, %s)", (user.id, amount, now))
                new_xp = amount
            else:
                new_xp = user_data['xp'] + amount
                if new_xp >= 1000 and user_data['xp'] < 1000:
                    await cur.execute("UPDATE activity_users SET xp = %s, max_reached_time = %s, reminders_sent = 0 WHERE user_id = %s", (new_xp, now, user.id))
                else:
                    await cur.execute("UPDATE activity_users SET xp = %s WHERE user_id = %s", (new_xp, user.id))
                    
    await ctx.respond(f"Sėkmingai pridėta {amount} XP vartotojui {user.mention}. Dabar jis turi {new_xp} XP.", ephemeral=True)

@bot.slash_command(name='remove_xp', description='Remove XP from a user')
@commands.check(is_admin)
async def remove_xp(ctx, user: discord.Option(discord.User, "The user"), amount: discord.Option(int, "Amount of XP")):
    async with db_pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM activity_users WHERE user_id = %s", (user.id,))
            user_data = await cur.fetchone()
            
            if not user_data:
                await ctx.respond(f"Vartotojas {user.mention} neturi jokio XP.", ephemeral=True)
                return
                
            new_xp = max(0, user_data['xp'] - amount)
            # If they drop below 1000, remove max_reached_time
            if new_xp < 1000 and user_data['xp'] >= 1000:
                await cur.execute("UPDATE activity_users SET xp = %s, max_reached_time = NULL WHERE user_id = %s", (new_xp, user.id))
            else:
                await cur.execute("UPDATE activity_users SET xp = %s WHERE user_id = %s", (new_xp, user.id))
                
    await ctx.respond(f"Sėkmingai atimta {amount} XP iš vartotojo {user.mention}. Dabar jis turi {new_xp} XP.", ephemeral=True)

@bot.slash_command(name='reset_xp', description='Reset user XP to 0')
@commands.check(is_admin)
async def reset_xp(ctx, user: discord.Option(discord.User, "The user")):
    async with db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("UPDATE activity_users SET xp = 0, max_reached_time = NULL, reminders_sent = 0 WHERE user_id = %s", (user.id,))
    await ctx.respond(f"Vartotojo {user.mention} XP sėkmingai nuresetintas į 0.", ephemeral=True)

@bot.slash_command(name='give_discount', description='Generate a discount code and send to user')
@commands.check(is_admin)
async def give_discount(ctx, user: discord.Option(discord.User, "The user"), percent: discord.Option(int, "Discount percentage (1-100)")):
    await ctx.defer(ephemeral=True)
    
    url_cat = 'https://plugin.tebex.io/listing'
    key = {'X-Tebex-Secret': TEBEX_SECRET}
    cat_resp = requests.get(url_cat, headers=key)
    
    category_id = None
    if cat_resp.status_code == 200:
        categories = cat_resp.json().get('categories', [])
        for c in categories:
            if c['name'].lower() == 'resources':
                category_id = c['id']
                break

    if not category_id:
        await ctx.followup.send("Klaida: Nerasta 'Resources' kategorija parduotuvėje.", ephemeral=True)
        return

    coupon_code = os.urandom(4).hex().upper()
    url_coupon = 'https://plugin.tebex.io/coupons'
    coupon_data = {
        "code": coupon_code,
        "effective_on": "category",
        "categories": [category_id],
        "discount_type": "percentage",
        "discount_amount": percent,
        "discount_percentage": percent,
        "redeem_limit": 1,
        "expire_never": True,
        "basket_type": "both",
        "minimum": 0,
        "note": f"Admin gift for {user.name}"
    }
    resp = requests.post(url_coupon, headers=key, json=coupon_data)

    if resp.status_code in [200, 201]:
        try:
            await user.send(f"🎁 Administratorius tau padovanojo **{percent}%** nuolaidą!\nTavo Tebex kupono kodas (Taikoma 'Resources' kategorijai): `{coupon_code}`\nPanaudok jį mūsų parduotuvėje!")
        except discord.Forbidden:
            await ctx.followup.send(f"Klaida: Negaliu išsiųsti asmeninės žinutės {user.mention}. Prašome jo paprašyti įjungti DM.", ephemeral=True)
            return
        
        await ctx.followup.send(f"Sėkmingai sugeneruotas {percent}% kuponas ir išsiųstas {user.mention} į PM!", ephemeral=True)
    else:
        await ctx.followup.send("Įvyko klaida generuojant kuponą per Tebex API.", ephemeral=True)

bot.run(TOKEN)

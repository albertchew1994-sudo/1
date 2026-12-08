# AutoTraderEA: automated trading on MT5, controlled from your Android phone

The MT5 Android app **cannot run bots**. So the bot runs on MT5 on a PC or a VPS
(a rented computer that stays online all the time), and your phone logs into the
**same account** to watch trades, close them by hand and get push alerts.

```
 [ PC or VPS: MT5 + AutoTraderEA ]  --trades-->  [ Your broker account ]  <--views/controls--  [ Android MT5 app ]
                 |                                                                                   ^
                 +---------------------------- push notifications ----------------------------------+
```

---

## What the bot does

| Part | Rule (default) |
|---|---|
| Entry BUY | 9 EMA crosses **above** 21 EMA, price **above** 200 EMA, RSI between 50 and 70 |
| Entry SELL | 9 EMA crosses **below** 21 EMA, price **below** 200 EMA, RSI between 30 and 50 |
| Stop loss | 1.5 × ATR(14) |
| Take profit | 2 × the stop distance (2:1 reward:risk) |
| Breakeven | Stop moves to the entry price once the trade is +1R |
| Lot size | Calculated so a stop-out loses **1% of equity** |
| Daily stop | If equity drops **3%** in a day: closes its trades and stops until tomorrow |
| Max trades | 3 new trades per day, 1 open trade at a time per chart |
| Filters | Trades only 07:00–20:00 server time, skips trades when the spread is too wide |
| Signals | Uses closed candles only (no repainting) |

Every setting can be changed in the EA's **Inputs** tab.

---

## Step 1: Install MT5 on a Windows PC (one time, ~10 min)

1. Download MT5 from **your broker's website** (or metatrader5.com).
2. Log in with the **same account** you use on your phone
   (**File → Login to Trade Account**). **Start with a DEMO account.**

> Mac: use the official MT5 for Mac from metatrader5.com. No PC at all: go straight
> to a Windows VPS (Step 5, option B) and do Steps 1–4 there through Remote Desktop.

## Step 2: Add the bot

1. In MT5: **File → Open Data Folder** → open `MQL5` → `Experts`.
2. Copy `AutoTraderEA.mq5` into that folder.
3. Back in MT5, press **F4** to open MetaEditor, open `AutoTraderEA.mq5`, and press
   **F7 (Compile)**. The bottom panel should say `0 errors`.
4. In MT5, right-click **Expert Advisors** in the Navigator panel → **Refresh**.

## Step 3: Backtest first (don't skip this)

1. **View → Strategy Tester** (Ctrl+R).
2. Expert: `AutoTraderEA`, Symbol: e.g. `XAUUSD` or `EURUSD`, Timeframe: **M15**.
3. Modelling: **Every tick based on real ticks**, Dates: the last 1–2 years.
4. Press **Start**, then check the **Backtest** tab: net profit, max drawdown, profit factor.
5. If the results are poor, change the inputs (timeframe, EMAs, ATR multiplier) and test again.
   Don't over-tune: settings fitted perfectly to past data usually fail live.

## Step 4: Run it on a demo account

1. Open a chart for your symbol (any timeframe; the EA uses the `Signal timeframe` input).
2. Drag `AutoTraderEA` from the Navigator onto the chart.
3. **Common** tab: tick **Allow Algo Trading**. **Inputs** tab: adjust if needed. Click **OK**.
4. Press the **Algo Trading** button on the toolbar so it turns **green**.
5. A smiling hat icon on the chart's top-right corner means the bot is running.
6. Want several symbols? Attach it to one chart per symbol, **each with a different Magic number**.

Let it run on demo for **at least 2–4 weeks** before you think about real money.

## Step 5: Keep it running 24/5 (VPS)

The bot only trades while MT5 is open and online. Your choices:

**A. MetaQuotes built-in VPS (easiest, about $10–15/month)**
1. In the Navigator, right-click your account → **Register a Virtual Server**.
2. Choose a plan and pay. MT5 picks the server closest to your broker.
3. Attach the EA to your charts as in Step 4, then right-click the VPS entry →
   **Synchronize Experts, Indicators** (or **Migrate**). The bot now runs on the VPS,
   and you can close your PC.
4. After you change any setting on your PC, synchronize again.

**B. Any Windows VPS (from about $5–20/month)**
Rent a Windows VPS (ideally a forex VPS near your broker's server), connect with
Remote Desktop, install MT5 there and do Steps 1–4. Leave MT5 open.

## Step 6: Connect your Android phone

1. **Push alerts:** in the MT5 Android app, open **Settings** and find your
   **MetaQuotes ID** (an 8-character code, in the Messages/Chat section).
2. On the PC or VPS running the bot: **Tools → Options → Notifications** → tick
   **Enable Push Notifications** → paste the MetaQuotes ID → **Test**.
   A test message should arrive on your phone.
3. From then on you get a message every time the bot opens or closes a trade or hits the daily limit.
4. In the Android app, the **Trade** tab shows the bot's positions live. You can close
   or edit any of them by hand at any time.

**Emergency stop from your phone:** close the positions in the app. To stop new trades,
turn **Algo Trading** off on the PC or VPS (over Remote Desktop), or set
`Max new trades per day` to 0.

---

## Settings cheat-sheet

| Input | What it does | Safer value |
|---|---|---|
| `Risk per trade (%)` | % of equity lost if the stop is hit | 0.5–1 |
| `Fixed lot` | Overrides risk % if above 0 | 0 |
| `Stop loss = ATR x` | Wider = fewer stop-outs but bigger lots needed | 1.5–2.5 |
| `Take profit = SL x` | Reward:risk | 1.5–3 |
| `Daily loss limit %` | Stops trading for the day | 2–3 |
| `Max spread (points)` | Gold often needs 30–60, EURUSD 10–20 | depends on broker |
| `Trading hours` | Broker **server** time (shown in Market Watch) | London + NY session |

If the log says *"calculated lot is below broker minimum"*, your account is too small for
that risk % and stop size. The bot will **not** round the lot up, which protects you.
Raise the risk % carefully, use a cent account, or pick a symbol with smaller moves.

## Troubleshooting (Toolbox → Experts / Journal tab)

| Message | Fix |
|---|---|
| `Algo Trading is OFF` | Click the Algo Trading toolbar button so it turns green |
| `Live trading not allowed` | EA properties → Common → tick Allow Algo Trading |
| `retcode 10030 / unsupported filling` | Tell me your broker and I'll adjust it |
| `Invalid stops` | The broker's minimum stop distance is large: raise `Stop loss = ATR x` |
| No trades for days | Normal: crossovers that pass all the filters are fairly rare on M15+ |

---

⚠️ **Risk warning:** this is educational code, not financial advice. No strategy wins
all the time, and past backtest results do not guarantee future results. Leveraged
forex and CFD trading can lose more than you expect. Always run it on demo first, and
only trade money you can afford to lose.

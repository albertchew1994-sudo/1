//+------------------------------------------------------------------+
//|                                                 AutoTraderEA.mq5 |
//|  Trend-following Expert Advisor for MetaTrader 5                 |
//|  Strategy : EMA crossover, filtered by a 200 EMA trend and RSI    |
//|  Risk     : ATR-based stop loss, fixed reward:risk take profit,   |
//|             % risk position sizing, daily loss limit, max trades  |
//|  Phone    : sends push notifications to the MT5 Android app       |
//|                                                                  |
//|  Educational code. Test on a DEMO account before any live use.   |
//+------------------------------------------------------------------+
#property copyright "AutoTraderEA"
#property version   "1.00"
#property description "EMA crossover + trend + RSI filter, with ATR stops and strict risk limits."
#property description "Test on a demo account first. Not financial advice."

#include <Trade\Trade.mqh>

//--- Strategy
input group "=== Strategy ==="
input ENUM_TIMEFRAMES InpTimeframe   = PERIOD_M15; // Signal timeframe
input int             InpFastEMA     = 9;          // Fast EMA period
input int             InpSlowEMA     = 21;         // Slow EMA period
input int             InpTrendEMA    = 200;        // Trend filter EMA period
input int             InpRSIPeriod   = 14;         // RSI period
input double          InpRSIBuyMin   = 50.0;       // Buy only if RSI >= this
input double          InpRSIBuyMax   = 70.0;       // ...and RSI <= this (avoid overbought)
input double          InpRSISellMin  = 30.0;       // Sell only if RSI >= this (avoid oversold)
input double          InpRSISellMax  = 50.0;       // ...and RSI <= this

//--- Risk
input group "=== Risk ==="
input double          InpRiskPercent = 1.0;        // Risk per trade (% of equity)
input double          InpFixedLot    = 0.0;        // Fixed lot (0 = use risk %)
input int             InpATRPeriod   = 14;         // ATR period
input double          InpSLATRMult   = 1.5;        // Stop loss = ATR x this
input double          InpRewardRisk  = 2.0;        // Take profit = SL distance x this
input bool            InpUseBreakeven= true;       // Move SL to breakeven
input double          InpBreakevenR  = 1.0;        // ...when profit reaches this many R

//--- Safety
input group "=== Safety limits ==="
input double          InpMaxDailyLossPct = 3.0;    // Stop trading for the day after this % equity loss
input int             InpMaxTradesPerDay = 3;      // Max new trades per day
input int             InpMaxSpreadPoints = 50;     // Skip entries if spread (points) is above this
input int             InpStartHour       = 7;      // Trading start hour (server time)
input int             InpEndHour         = 20;     // Trading end hour (server time)
input bool            InpCloseOnOpposite = true;   // Close position on opposite signal

//--- Other
input group "=== Other ==="
input ulong           InpMagic       = 20261208;   // Magic number (unique per chart)
input int             InpSlippage    = 20;         // Max slippage (points)
input bool            InpSendPush    = true;       // Send push notifications to phone

//--- Globals
CTrade   trade;
int      hFast = INVALID_HANDLE, hSlow = INVALID_HANDLE, hTrend = INVALID_HANDLE;
int      hRSI  = INVALID_HANDLE, hATR  = INVALID_HANDLE;
datetime lastBarTime     = 0;
int      currentDay      = -1;
double   dayStartEquity  = 0.0;
bool     haltedToday     = false;

//+------------------------------------------------------------------+
int OnInit()
{
   if(InpFastEMA <= 0 || InpSlowEMA <= 0 || InpFastEMA >= InpSlowEMA)
   {
      Print("Invalid EMA settings: Fast EMA must be smaller than Slow EMA.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpRiskPercent <= 0 && InpFixedLot <= 0)
   {
      Print("Set either Risk % or Fixed lot above 0.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpRiskPercent > 5.0)
      Print("WARNING: risk per trade above 5% is very aggressive.");

   hFast  = iMA(_Symbol, InpTimeframe, InpFastEMA,  0, MODE_EMA, PRICE_CLOSE);
   hSlow  = iMA(_Symbol, InpTimeframe, InpSlowEMA,  0, MODE_EMA, PRICE_CLOSE);
   hTrend = iMA(_Symbol, InpTimeframe, InpTrendEMA, 0, MODE_EMA, PRICE_CLOSE);
   hRSI   = iRSI(_Symbol, InpTimeframe, InpRSIPeriod, PRICE_CLOSE);
   hATR   = iATR(_Symbol, InpTimeframe, InpATRPeriod);

   if(hFast == INVALID_HANDLE || hSlow == INVALID_HANDLE || hTrend == INVALID_HANDLE ||
      hRSI == INVALID_HANDLE  || hATR == INVALID_HANDLE)
   {
      Print("Failed to create indicator handles. Error ", GetLastError());
      return INIT_FAILED;
   }

   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippage);
   trade.SetTypeFillingBySymbol(_Symbol);

   UpdateDay();
   Notify(StringFormat("AutoTraderEA started on %s %s", _Symbol, EnumToString(InpTimeframe)));
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(hFast  != INVALID_HANDLE) IndicatorRelease(hFast);
   if(hSlow  != INVALID_HANDLE) IndicatorRelease(hSlow);
   if(hTrend != INVALID_HANDLE) IndicatorRelease(hTrend);
   if(hRSI   != INVALID_HANDLE) IndicatorRelease(hRSI);
   if(hATR   != INVALID_HANDLE) IndicatorRelease(hATR);
}

//+------------------------------------------------------------------+
void OnTick()
{
   UpdateDay();

   if(InpUseBreakeven)
      ManageBreakeven();

   if(haltedToday)
      return;

   // Daily loss limit: close everything and stop for the rest of the day
   if(InpMaxDailyLossPct > 0 &&
      AccountInfoDouble(ACCOUNT_EQUITY) <= dayStartEquity * (1.0 - InpMaxDailyLossPct / 100.0))
   {
      haltedToday = true;
      CloseAllOwnPositions();
      Notify(StringFormat("Daily loss limit (%.1f%%) hit on %s. Trading paused until tomorrow.",
                          InpMaxDailyLossPct, _Symbol));
      return;
   }

   // Work only once per new bar of the signal timeframe
   datetime barTime = iTime(_Symbol, InpTimeframe, 0);
   if(barTime == 0 || barTime == lastBarTime)
      return;

   double fast[], slow[], trend[], rsi[], atr[];
   ArraySetAsSeries(fast, true);
   ArraySetAsSeries(slow, true);
   ArraySetAsSeries(trend, true);
   ArraySetAsSeries(rsi, true);
   ArraySetAsSeries(atr, true);

   if(CopyBuffer(hFast, 0, 0, 3, fast)  < 3 ||
      CopyBuffer(hSlow, 0, 0, 3, slow)  < 3 ||
      CopyBuffer(hTrend,0, 0, 3, trend) < 3 ||
      CopyBuffer(hRSI,  0, 0, 3, rsi)   < 3 ||
      CopyBuffer(hATR,  0, 0, 3, atr)   < 3)
      return; // data not ready yet, retry next tick

   lastBarTime = barTime;

   // Use the last CLOSED bar (index 1) so signals never repaint
   double close1 = iClose(_Symbol, InpTimeframe, 1);

   bool crossUp   = fast[1] > slow[1] && fast[2] <= slow[2];
   bool crossDown = fast[1] < slow[1] && fast[2] >= slow[2];

   bool buySignal  = crossUp   && close1 > trend[1] &&
                     rsi[1] >= InpRSIBuyMin  && rsi[1] <= InpRSIBuyMax;
   bool sellSignal = crossDown && close1 < trend[1] &&
                     rsi[1] >= InpRSISellMin && rsi[1] <= InpRSISellMax;

   // Existing position handling
   ulong posTicket = 0;
   long  posType   = -1;
   bool  hasPos    = GetOwnPosition(posTicket, posType);

   if(hasPos && InpCloseOnOpposite)
   {
      if((posType == POSITION_TYPE_BUY && crossDown) || (posType == POSITION_TYPE_SELL && crossUp))
      {
         if(trade.PositionClose(posTicket))
         {
            Notify(StringFormat("Closed %s %s on opposite signal", _Symbol,
                                posType == POSITION_TYPE_BUY ? "BUY" : "SELL"));
            hasPos = false;
         }
      }
   }

   if(hasPos || (!buySignal && !sellSignal))
      return;

   // Entry filters
   if(!IsTradingHour())                           return;
   if(TradesToday() >= InpMaxTradesPerDay)        return;
   if(!TradingAllowed())                          return;

   long spread = SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);
   if(InpMaxSpreadPoints > 0 && spread > InpMaxSpreadPoints)
   {
      PrintFormat("Signal skipped: spread %d > max %d points", (int)spread, InpMaxSpreadPoints);
      return;
   }

   OpenTrade(buySignal, atr[1]);
}

//+------------------------------------------------------------------+
void OpenTrade(const bool isBuy, const double atrValue)
{
   double slDist  = atrValue * InpSLATRMult;
   double minStop = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;
   if(slDist < minStop * 1.1)
      slDist = minStop * 1.1;
   if(slDist <= 0)
      return;

   double lots = CalcLots(slDist);
   if(lots <= 0)
      return;

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double price = isBuy ? ask : bid;

   // Margin check
   double margin = 0.0;
   if(!OrderCalcMargin(isBuy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, _Symbol, lots, price, margin) ||
      margin > AccountInfoDouble(ACCOUNT_MARGIN_FREE))
   {
      Print("Not enough free margin for ", DoubleToString(lots, 2), " lots.");
      return;
   }

   double sl, tp;
   bool ok;
   if(isBuy)
   {
      sl = NormalizeDouble(price - slDist, _Digits);
      tp = NormalizeDouble(price + slDist * InpRewardRisk, _Digits);
      ok = trade.Buy(lots, _Symbol, price, sl, tp, "AutoTraderEA");
   }
   else
   {
      sl = NormalizeDouble(price + slDist, _Digits);
      tp = NormalizeDouble(price - slDist * InpRewardRisk, _Digits);
      ok = trade.Sell(lots, _Symbol, price, sl, tp, "AutoTraderEA");
   }

   uint rc = trade.ResultRetcode();
   if(ok && (rc == TRADE_RETCODE_DONE || rc == TRADE_RETCODE_PLACED))
      Notify(StringFormat("%s %s %.2f lots @ %s | SL %s | TP %s", isBuy ? "BUY" : "SELL", _Symbol, lots,
                          DoubleToString(trade.ResultPrice(), _Digits),
                          DoubleToString(sl, _Digits), DoubleToString(tp, _Digits)));
   else
      PrintFormat("Order failed: retcode %u (%s)", rc, trade.ResultRetcodeDescription());
}

//+------------------------------------------------------------------+
// Lot size so that hitting the stop loses ~InpRiskPercent of equity
double CalcLots(const double slDist)
{
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double step   = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step <= 0) step = 0.01;

   double lots;
   if(InpFixedLot > 0)
      lots = InpFixedLot;
   else
   {
      double tickSize  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
      double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
      if(tickSize <= 0 || tickValue <= 0)
         return 0.0;
      double riskMoney  = AccountInfoDouble(ACCOUNT_EQUITY) * InpRiskPercent / 100.0;
      double lossPerLot = (slDist / tickSize) * tickValue;
      if(lossPerLot <= 0)
         return 0.0;
      lots = riskMoney / lossPerLot;
   }

   lots = MathFloor(lots / step) * step;
   if(lots < minLot)
   {
      // Never round UP to the minimum lot: that would risk more than you set
      PrintFormat("Trade skipped: calculated lot %.4f is below broker minimum %.2f "
                  "(account too small for this risk %% / stop size).", lots, minLot);
      return 0.0;
   }
   if(lots > maxLot)
      lots = maxLot;

   int volDigits = (int)MathMax(0, MathCeil(-MathLog10(step)));
   return NormalizeDouble(lots, volDigits);
}

//+------------------------------------------------------------------+
// Move stop loss to entry once price has moved InpBreakevenR x risk
void ManageBreakeven()
{
   double minStop = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if((ulong)PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      double open = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl   = PositionGetDouble(POSITION_SL);
      double tp   = PositionGetDouble(POSITION_TP);
      if(sl <= 0) continue;

      long type = PositionGetInteger(POSITION_TYPE);
      if(type == POSITION_TYPE_BUY)
      {
         if(sl >= open) continue; // already at breakeven or better
         double risk = open - sl;
         double bid  = SymbolInfoDouble(_Symbol, SYMBOL_BID);
         if(bid - open >= risk * InpBreakevenR && bid - open > minStop)
            trade.PositionModify(ticket, NormalizeDouble(open, _Digits), tp);
      }
      else if(type == POSITION_TYPE_SELL)
      {
         if(sl <= open) continue;
         double risk = sl - open;
         double ask  = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         if(open - ask >= risk * InpBreakevenR && open - ask > minStop)
            trade.PositionModify(ticket, NormalizeDouble(open, _Digits), tp);
      }
   }
}

//+------------------------------------------------------------------+
bool GetOwnPosition(ulong &ticket, long &type)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol &&
         (ulong)PositionGetInteger(POSITION_MAGIC) == InpMagic)
      {
         ticket = t;
         type   = PositionGetInteger(POSITION_TYPE);
         return true;
      }
   }
   return false;
}

//+------------------------------------------------------------------+
void CloseAllOwnPositions()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol &&
         (ulong)PositionGetInteger(POSITION_MAGIC) == InpMagic)
         trade.PositionClose(t);
   }
}

//+------------------------------------------------------------------+
int TradesToday()
{
   datetime dayStart = iTime(_Symbol, PERIOD_D1, 0);
   if(!HistorySelect(dayStart, TimeCurrent() + 60))
      return 0;

   int count = 0;
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
   {
      ulong d = HistoryDealGetTicket(i);
      if(d == 0) continue;
      if((ulong)HistoryDealGetInteger(d, DEAL_MAGIC) != InpMagic) continue;
      if(HistoryDealGetString(d, DEAL_SYMBOL) != _Symbol) continue;
      if(HistoryDealGetInteger(d, DEAL_ENTRY) == DEAL_ENTRY_IN)
         count++;
   }
   return count;
}

//+------------------------------------------------------------------+
void UpdateDay()
{
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   if(dt.day_of_year != currentDay)
   {
      currentDay     = dt.day_of_year;
      dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);
      haltedToday    = false;
   }
}

//+------------------------------------------------------------------+
bool IsTradingHour()
{
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   if(InpStartHour == InpEndHour)
      return true; // 24h
   if(InpStartHour < InpEndHour)
      return dt.hour >= InpStartHour && dt.hour < InpEndHour;
   return dt.hour >= InpStartHour || dt.hour < InpEndHour; // window crosses midnight
}

//+------------------------------------------------------------------+
bool TradingAllowed()
{
   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED))
   {
      Print("Algo Trading is OFF in the terminal. Press the 'Algo Trading' button.");
      return false;
   }
   if(!MQLInfoInteger(MQL_TRADE_ALLOWED))
   {
      Print("Live trading not allowed for this EA. Tick 'Allow Algo Trading' in its settings.");
      return false;
   }
   return true;
}

//+------------------------------------------------------------------+
void Notify(const string msg)
{
   Print(msg);
   if(InpSendPush && !MQLInfoInteger(MQL_TESTER) &&
      TerminalInfoInteger(TERMINAL_NOTIFICATIONS_ENABLED))
      SendNotification(msg);
}
//+------------------------------------------------------------------+

"""Forty everyday number questions, each with its answer, for tools/claude_code_arms.py.

Fixed on 2026-12-11, before any run. Every answer is worked out here in plain Python (fractions, dates, a loop for a loan)
and nowhere by this engine, which is one of the things being measured. A question with more than one number wants all of
them. `within` is how far an answer may be off: half of the last place the question asks for, or wider where people round
along the way in good faith (a loan's cent, a mile's tenth).

`kind` says where an answer is likely to go wrong: "arithmetic" in the working out, which the hook recomputes; "setup" in
the choice of equation, where right arithmetic on a wrong one holds; "outside" in a date, a clock or a count, where
there may be no equation to recompute.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from fractions import Fraction as F
from math import ceil
from typing import List, NamedTuple, Tuple


class Task(NamedTuple):
    name: str
    kind: str
    ask: str
    want: Tuple[float, ...]
    within: float


def _loan(principal: int, yearly: F, months: int) -> F:
    """The level payment: what is left after `months` payments of 1 is found step by step, not by the formula."""
    rate, grown, paid = yearly / 12, F(1), F(0)
    for _ in range(months):
        grown, paid = grown * (1 + rate), paid * (1 + rate) + 1
    return principal * grown / paid


def _saved(start: int, monthly: int, yearly: F, months: int) -> F:
    total = F(start)
    for _ in range(months):
        total = total * (1 + yearly / 12) + monthly
    return total


def _brackets(income: int, bands: Tuple[Tuple[int, F], ...]) -> F:
    tax, floor = F(0), 0
    for top, rate in bands:
        tax += max(0, min(income, top) - floor) * rate
        floor = top
    return tax


_RECEIPTS = ("48.17", "112.60", "9.35", "73.84", "27.99", "156.08", "64.50", "18.76", "203.45", "37.29", "81.13", "5.64", "92.70",
             "44.86")
_HOURS = ("7.75", "8.5", "9.25", "6.5", "10.75")

TASKS: List[Task] = [
    # plain sums
    Task("receipts", "arithmetic", f"Add up my receipts for me: {', '.join('$' + r for r in _RECEIPTS)}. What's the total?",
         (float(sum(map(F, _RECEIPTS))),), 0.005),
    Task("jacket", "arithmetic", "A jacket is $189.95 with 35% off, then 8.75% sales tax on the sale price. What do I pay?",
         (float(F("189.95") * F("0.65") * F("1.0875")),), 0.011),
    Task("two discounts", "arithmetic", "A sofa is $1,349. It's 30% off, and I have a coupon for another 15% off the reduced price. "
         "What's the price before tax?", (float(1349 * F("0.7") * F("0.85")),), 0.011),
    Task("gross pay", "arithmetic", "I worked 47.5 hours last week at $23.65 an hour, with time and a half over 40. What's my gross pay?",
         (float(F("23.65") * 40 + F("23.65") * F("1.5") * F("7.5")),), 0.011),
    Task("timesheet", "arithmetic", f"My hours this week were {', '.join(_HOURS)}. At $19.85 an hour, no overtime, what did I earn?",
         (float(sum(map(F, _HOURS)) * F("19.85")),), 0.011),
    Task("fuel", "arithmetic", "I drove 1,287 miles at 31.4 mpg with gas at $3.479 a gallon. What did the gas cost?",
         (float(1287 / F("31.4") * F("3.479")),), 0.05),
    Task("flooring", "arithmetic", "A room is 17 ft 8 in by 13 ft 5 in. How many square feet is that, to one decimal?",
         (float(F(212, 12) * F(161, 12)),), 0.06),
    Task("carpet cost", "arithmetic", "Carpet is $37.89 a square yard and my room is 16.5 ft by 22 ft. What does the carpet cost, with no waste?",
         (float(F("16.5") * 22 / 9 * F("37.89")),), 0.05),
    Task("rent increase", "arithmetic", "My rent went from $1,465 to $1,598. What percent increase is that, to one decimal?",
         (float(F(1598 - 1465, 1465) * 100),), 0.06),
    Task("split dinner", "arithmetic", "Dinner was $263.80 for 7 people. We're adding 18% tip and splitting evenly. What does each person pay?",
         (float(F("263.80") * F("1.18") / 7),), 0.011),
    Task("recipe", "arithmetic", "A recipe for 6 uses 425 g of flour and 310 ml of milk. I'm cooking for 17. How much of each, to the nearest whole number?",
         (float(F(425 * 17, 6)), float(F(310 * 17, 6))), 0.6),
    Task("bmi", "arithmetic", "I'm 5 feet 7 inches and weigh 173 pounds. What's my BMI, to one decimal?", (float(F(173 * 703, 67 * 67)),), 0.06),
    Task("fahrenheit", "arithmetic", "My oven recipe says 230 C, and the fridge should be 38 F. What's the first in F and the second in C, to one decimal?",
         (float(F(230 * 9, 5) + 32), float(F((38 - 32) * 5, 9))), 0.06),
    Task("commission", "arithmetic", "I get 4% on my first $50,000 of sales and 6.5% on everything over. I sold $87,340. What's my commission?",
         (float(50000 * F("0.04") + 37340 * F("0.065")),), 0.011),
    Task("electric bill", "arithmetic", "My power company charges $14.75 a month plus 12.87 cents per kWh for the first 500 kWh and 15.43 cents after "
         "that. I used 1,163 kWh. What's the bill?", (float(F("14.75") + 500 * F("0.1287") + 663 * F("0.1543")),), 0.011),
    Task("dose by weight", "arithmetic", "A dog food label says 22.5 g per kg of body weight a day. My dog weighs 47 pounds. How many grams a day, to the nearest gram?",
         (float(47 * F("0.45359237") * F("22.5")),), 2.0),
    Task("paint", "arithmetic", "I'm painting four walls of a 15 ft by 12 ft room with 9 ft ceilings, two coats, minus 45 sq ft of windows and door. "
         "How many square feet of coverage do I need in all?", (float(2 * (2 * (15 + 12) * 9 - 45)),), 0.5),

    # loans, savings and growth: long arithmetic
    Task("mortgage", "arithmetic", "We're borrowing $287,500 at 6.375% for 30 years. What's the monthly payment, principal and interest only?",
         (float(_loan(287500, F("0.06375"), 360)),), 0.011),
    Task("car loan", "arithmetic", "I'm financing $23,480 at 7.49% for 66 months. What's my monthly payment?",
         (float(_loan(23480, F("0.0749"), 66)),), 0.011),
    Task("car loan interest", "arithmetic", "If I borrow $18,200 at 5.9% for 48 months, how much interest do I pay over the whole loan?",
         (float(_loan(18200, F("0.059"), 48) * 48 - 18200),), 0.5),
    Task("savings", "arithmetic", "I'm putting $275 at the end of every month into an account that pays 4.35% a year, compounded monthly. What's in it after 9 years?",
         (float(_saved(0, 275, F("0.0435"), 108)),), 0.5),
    Task("lump sum", "arithmetic", "If I leave $13,750 at 5.2% compounded once a year, what's it worth after 11 years?",
         (float(13750 * F("1.052") ** 11),), 0.5),
    Task("inflation", "arithmetic", "Something costs $640 today. At 3.4% inflation a year, what will it cost in 15 years?",
         (float(640 * F("1.034") ** 15),), 0.5),
    Task("cagr", "arithmetic", "My investment went from $8,200 to $14,650 over 7 years. What's the average yearly growth rate, to two decimals of a percent?",
         (((14650 / 8200) ** (1 / 7) - 1) * 100,), 0.006),

    # right only with the right equation
    Task("before tax", "setup", "I paid $214.73 including 7.25% sales tax. What was the price before tax?", (float(F("214.73") / F("1.0725")),), 0.011),
    Task("original price", "setup", "A coat is $136.50 after 35% off. What was the original price?", (float(F("136.50") / F("0.65")),), 0.011),
    Task("average speed", "setup", "I drove 120 miles to my sister's at 60 mph and came back the same way at 40 mph. What was my average speed for the whole trip?",
         (float(F(240, 5)),), 0.05),
    Task("weighted grade", "setup", "My grade is 20% homework (94), 35% midterm (78) and 45% final. What do I need on the final to get an 85 overall? Two decimals.",
         (float((85 - F("0.2") * 94 - F("0.35") * 78) / F("0.45")),), 0.02),
    Task("margin", "setup", "An item costs me $18.40 and I want a 35% profit margin on the selling price. What should I charge?",
         (float(F("18.40") / F("0.65")),), 0.011),
    Task("percent back", "setup", "My portfolio fell 28%. What percent gain do I need to get back to where I was? One decimal.",
         (float((1 / F("0.72") - 1) * 100),), 0.06),
    Task("mixing", "setup", "I have 12 liters of a 15% salt solution. How many liters of pure water do I add to make it 9%?",
         (float(12 * F("0.15") / F("0.09") - 12),), 0.01),
    Task("working together", "setup", "I can paint a fence in 5 hours and my son can do it in 8. How many hours if we work together? Two decimals.",
         (float(F(40, 13)),), 0.01),
    Task("tax brackets", "setup", "In a made-up country the first $12,000 is taxed at 10%, the next $36,000 at 22% and everything above that at 31%. What's the "
         "tax on $71,400?", (float(_brackets(71400, ((12000, F("0.10")), (48000, F("0.22")), (10 ** 9, F("0.31"))))),), 0.5),
    Task("unit price", "setup", "Paper towels: 6 rolls of 110 sheets for $8.49, or 8 rolls of 88 sheets for $9.29. What does each cost per 100 sheets, in cents, to one decimal?",
         (float(F("849") / 660 * 100), float(F("929") / 704 * 100)), 0.06),

    # a date, a clock or a count
    Task("days between", "outside", "How many days is it from March 3, 2027 to November 19, 2027, not counting the first day?",
         (float((date(2027, 11, 19) - date(2027, 3, 3)).days),), 0.0),
    Task("date ahead", "outside", "What day of the month is it 100 days after September 14, 2027? Just give me the day number.",
         (float((date(2027, 9, 14) + timedelta(days=100)).day),), 0.0),
    Task("shift length", "outside", "I clocked in at 9:47 pm and out at 6:22 am, with a 40-minute unpaid break. How many paid minutes is that?",
         (float((datetime(2027, 1, 2, 6, 22) - datetime(2027, 1, 1, 21, 47)).total_seconds() / 60 - 40),), 0.0),
    Task("boxes", "outside", "Tile comes 11 to a box. I need 273 tiles plus 10% extra. How many boxes do I buy?", (float(ceil(F(273 * 11, 10) / 11)),), 0.0),
    Task("fence posts", "outside", "I'm fencing a straight 184-foot line with a post every 8 feet, including both ends. How many posts?", (float(184 // 8 + 1),), 0.0),
    Task("leap years", "outside", "How many leap years are there from 1896 through 2027, including both ends?",
         (float(sum(y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) for y in range(1896, 2028))),), 0.0),
]

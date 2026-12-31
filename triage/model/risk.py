"""Finds complaints a person must read before anything is sent, by the words in them.

Plain rules, so that anyone can see why a complaint was held back. They follow gold/GUIDE.md: when in doubt, hold it.
"""

import re

_RULES = {
    "fraud": r"""
        identity\ (theft|thief|thieves) | identity\ (was|has\ been|is|got)\ stolen
        | stole | stolen | scam(med|mer|mers)?\b | \b(de)?fraud | unauthori[sz]ed
        | hacked | hacker | phishing | impersonat
        | (opened|taken\ out|applied\ for)\b.{0,40}\b(in|under)\ my\ name | never\ (opened|applied\ for|authorized)
        | (opened|taken\ out)\b.{0,40}\bwithout\ my\ (permission|consent|knowledge|authorization)
        | (did\ not|didn't|have\ not|haven't)\ (authori[sz]e|open(ed)?\ (an?|any|this|these|that|the)\b.{0,20}\baccount
            |(make|made)\ (this|these|that|those|the|any)\b.{0,20}
              \b(charge|purchase|transaction|withdrawal|transfer|payment))
        | \b(is|are|was|were)\ not\ (mine\b|my\ (account|debt|loan|charge)) | \b(isn't|aren't|wasn't|weren't)\ mine\b
        | (someone|somebody)\b.{0,30}\b(us(ed|ing)|got|took|has|had|stealing)\b.{0,30}\bmy\ (\w+\ )?
          (card|identity|information|info|name|account|social|ssn?)\b
    """,
    "legal": r"""
        lawsuit | \b(su(e|ed|ing)|litigat(e|ion))\b | \b(my|an?|hired|the)\ (lawyer|attorney)\b(?!('s)?\ general)
        | (hired|contacted|retained|consulted)\b.{0,20}\b(lawyer|attorney|legal\ counsel)\b(?!('s)?\ general)
        | \b(to|in)\ (small\ claims\ )?court\b | court\ (date|hearing|summons) | small\ claims | summons | served\ with
        | (take|taking|pursue|seek)\ legal\ action | wage\ garnish | garnish(ed|ment|ing)?\b
    """,
    "hardship": r"""
        foreclos | evict | homeless | repossess | \brepo(ed|'d)?\b | (lose|losing|lost)\ (my|our)\ (home|house|car|job)
        | (can't|cannot|can\ not|unable\ to|couldn't)\ (afford|pay\ (my|our|for)\ (rent|bills|food|medic))
        | \b(food|rent|medicine|medication|utilities)\b.{0,30}\b(afford|pay\ for)\b
        | passed\ away | \bdied\b | deceased | death\ of | cancer | \bhospital(i[sz]ed)?\b | terminal(ly)?\ ill | chemo
        | financial\ hardship | laid\ off | unemployed | cost(ing)?\ me\ my\ job
        | money\b.{0,30}\bto\ (survive|live\ on)\b
    """,
    "person at risk": r"""
        \belder(ly)?\b | disabled | disability | dementia | alzheimer
        | suicid | kill\ (myself|me) | end\ my\ life | harm\ myself
        | threaten(ed|ing|s)?\ (to\ )?(hurt|harm|kill|beat|me\ with\ (violence|jail|arrest))
        | threaten(ed|ing|s)?\ (me|us)\b
        | domestic\ (violence|abuse)
        | stalk(ed|ing|er)
    """,
}
_FIND = {name: re.compile(rule, re.VERBOSE | re.IGNORECASE) for name, rule in _RULES.items()}


def reasons(text: str) -> list[str]:
    """Why a person must read this. Empty when nothing was found."""
    plain = " ".join(text.replace("’", "'").split())
    return [name for name, rule in _FIND.items() if rule.search(plain)]

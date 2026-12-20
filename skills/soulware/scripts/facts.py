"""Conservative triage for editorial review. No authorship or truth score."""
import re
from collections import Counter


def terms(*patterns):
    return r"\b(?:" + "|".join(patterns) + r")\b"


SIGNALS = {
    "metric": terms(
        r"median\w*|average|mean|mode|rate|frequency|severity|total|proportion|incidence|prevalence",
        r"медиан\w*|средн(?:ее|яя|его|ей|ем)|частот\w*|тяжест\w*|численност\w*|дол[яию]|уровень",
        r"durchschnitt\w*|mittelwert|häufigkeit|schweregrad|moyenne|médiane|fréquence|gravité",
        r"media|promedio|mediana|média|frequenza|frecuencia|frequência|gravità|gravedad|gravidade",
    ),
    "causality": terms(
        r"caus(?:e|es|ed)|leads? to|led to|linked to|associated with|correlat\w*|results? in",
        r"приводит к|привел[аои]? к|привёл к|вызва\w*|коррел\w*|связано с",
        r"verursacht|führt zu|korreliert|entraîne|provoque|associé à|causa|provoca|causou|provocó",
    ),
    "commitment": terms(
        r"recommend\w*|suggest\w*|agreed|confirmed|requested|agreed to|willing to",
        r"рекоменд\w*|готов[аы]?|предложил[аи]?|подтвердил[аи]?|согласил(?:ась|ся|ись)",
        r"empfehl\w*|empfohl\w*|erforderlich|notwendig|vorgeschrieben|empfiehlt",
        r"recommand\w*|obligatoire|recomend\w*|consigli\w*|obbligatori\w*|obrigatóri\w*",
    ),
    "interval": terms(
        r"daily|weekly|monthly|quarterly|annually|annual|per year|per month|each month|every year",
        r"ежедневн\w*|еженедельн\w*|ежемесячн\w*|ежегодн\w*|в год|в месяц|в неделю",
        r"annuel\w*|mensuel\w*|hebdomadaire\w*|quotidien\w*|tous les|toutes les",
        r"jährlich\w*|monatlich\w*|wöchentlich\w*|täglich\w*|anual\w*|mensal\w*|semanal\w*",
        r"annuale|ogni|mensile|settimanale|al mes|al año|mensual\w*",
    ),
    "trigger": terms(
        r"со дня \w+|с даты \w+|с момента \w+|с момента передачи|на дату \w+",
        r"from (?:the )?date of \w+|upon \w+|on (?:purchase|installation|delivery|activation)",
        r"à compter de \w+|ab (?:kauf|lieferung|installation)|desde la fecha de \w+",
    ),
    "certainty": terms(
        r"draft|preliminary|tentative|provisional|final|confirmed|definitive|binding",
        r"предварительн\w*|окончательн\w*|подтвержд[её]н\w*|ориентировочн\w*",
        r"vorläufig\w*|endgültig\w*|provisoire\w*|définitif\w*|définitive\w*",
        r"preliminar\w*|estimativa\w*|definitiv[oa]s?|provvisori[oa]|provisional\w*",
    ),
    "scope": terms(
        r"except|excluding|including|unless|only if|inclusive|exclusive",
        r"кроме|исключая|включая|за исключением|только если|только для|исключительно для|в первую очередь",
        r"sauf|y compris|hors|au moins|au plus|plus de|ou plus",
        r"excepto|salvo|incluido|al menos|como máximo|como mínimo",
        r"außer|ausgenommen|mindestens|höchstens",
        r"exceto|incluindo|no mínimo|no máximo|almeno|tranne|oppure|esclus[oi]",
    ),
    "schedule": terms(
        r"business days?|working days?|calendar days?|рабоч\w* д(?:н\w*|ень)|календарн\w* д(?:н\w*|ень)",
        r"jours? (?:ouvrés?|ouvrables?|calendaires?)|d[ií]as? (?:hábiles|naturales|úteis|corridos)",
        r"werktage\w*|arbeitstage\w*|kalendertage\w*|giorni (?:lavorativi|solari)",
        r"postponed|delayed|brought forward|rinviat[oa]|anticipat[oa]|reportée?|avancée?",
        r"à la (?:livraison|commande|réception|signature)|on (?:delivery|receipt|order|signature)",
        r"при (?:доставке|получении|подписании|заказе)",
    ),
    "forecast": terms(
        r"expects?|expected|projected|predicted|forecasts?|plans? to|scheduled to",
        r"ожида\w*|прогноз\w*|планируется|prévu\w*|prévoit|voraussichtlich|erwartet",
        r"se prevé|previst[ao]s?|si prevede|estima-se",
    ),
    "written_units": terms(
        r"euros?|dollars?|reais|dólares|рубл(?:ь|я|ей)|евро|доллар(?:а|ов)?",
        r"percentage points?|percent|per cent|prozentpunkte?|prozent|pour cent|points de pourcentage",
        r"puntos porcentuales|por ciento|pontos percentuais|por cento|punti percentuali|per cento",
        r"процентн\w* пункт\w*|процент(?:а|ов)?",
    ),
    "form": terms(r"schriftform|schriftlich\w*|mündlich\w*|in writing|orally|письменно|устно"),
    "period": terms(
        r"year.over.year|month.over.month|quarter.over.quarter|last year|last month|last quarter",
        r"год к году|за прошлый год|предыдущего года|прошлого года|квартал к кварталу",
        r"año anterior|mes anterior|trimestre anterior|ano anterior|mês anterior|anno precedente|"
        r"année précédente|mois précédent|vorjahr\w*|vorquartal\w*",
    ),
    "outcome": terms(
        r"прибыл[ьи]|убыток|убытк[аи]|profit|loss|gain|deficit|surplus|gewinn|verlust|bénéfice|perte",
        r"ganancia|pérdida|lucro|prejuízo|utile|perdita|approved|rejected|accepted|declined",
        r"одобр\w*|отклон\w*|принят[аоы]?|отказано|approuvé\w*|rejeté\w*|genehmigt|abgelehnt",
    ),
}

# Report substitutions of written quantities, retaining the actual words.
COUNT = re.compile(terms(
    r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred",
    r"два|две|три|четыре|пять|шесть|семь|восемь|девять|десять|двадцать|тридцать|сто",
    r"deux|trois|quatre|cinq|sept|huit|neuf|dix|vingt|trente|cent",
    r"zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|zwanzig|dreissig|hundert",
    r"dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|veinte|treinta|cien",
    r"dois|duas|três|quatro|sete|oito|nove|dez|vinte|trinta|cem",
    r"due|tre|quattro|cinque|sei|sette|otto|dieci|venti|trenta|cento",
), re.I)


def written_counts(text):
    return Counter(COUNT.findall(text.casefold()))


def amount_key(value):
    """Canonical spelling for a few unambiguous currencies, for triage only."""
    for symbol, pattern in (("€", "euros?|eur|€"), ("₽", "рубл(?:ь|я|ей)|руб|rub|₽"),
                            ("£", "gbp|£")):
        match = re.fullmatch(rf"(?:{pattern})([\d.,]+)|([\d.,]+)(?:{pattern})", value, re.I)
        if match:
            return symbol + (match[1] or match[2])
    return value


def triage(changes):
    """Keep all raw differences. Prioritize direct substitutions over paraphrases."""
    high = []
    for key, row in changes.items():
        old, new = row["removed"], row["added"]
        both = bool(old and new)
        if key == "direction":
            def decreasing(term):
                return term.startswith(("сниз", "упал", "сократ", "fell", "decreas"))
            urgent = both and Counter(map(decreasing, old)) != Counter(map(decreasing, new))
        elif key in {"written_units", "obligations", "time", "location", "form", "outcome",
                     "interval", "metric", "commitment", "certainty", "trigger",
                     "party_order", "name_order", "written_amounts"}:
            urgent = both
        elif key == "written_counts":
            urgent = both and "numbers" not in changes
        elif key == "numbers":
            urgent = both and Counter(map(amount_key, old)) != Counter(map(amount_key, new))
        elif key == "number_context":
            urgent = len(old) >= 2 and len(new) >= 2
        elif key == "negation_context":
            urgent = both and Counter(" ".join(old).split()) == Counter(" ".join(new).split())
        else:
            urgent = True
        if urgent:
            high.append(key)
    return {"priority": sorted(high), "review": sorted(set(changes) - set(high))}

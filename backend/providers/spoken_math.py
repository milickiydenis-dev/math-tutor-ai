"""Conservative, editable math suggestions. Never evaluate or grade a transcript."""
import re

SMALL={
 "en":"zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen",
 "ru":"ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать",
 "de":"null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn"}
TENS={"en":"twenty thirty forty fifty sixty seventy eighty ninety",
      "ru":"двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто",
      "de":"zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig"}
OPS={
 "en":{"multiplied by":"*","times":"*","divided by":"/","over":"/","minus":"-","negative":"-","plus":"+","equals":"=","point":".","percent":"%"},
 "ru":{"умножить на":"*","умножить":"*","разделить на":"/","делить на":"/","делённое на":"/","плюс":"+","минус":"-","равно":"=","запятая":".","процентов":"%"},
 "de":{"mal":"*","geteilt durch":"/","durch":"/","minus":"-","plus":"+","ist gleich":"=","gleich":"=","komma":".","prozent":"%"}}
DEN={"en":["half halves","third thirds","fourth fourths quarter quarters","fifth fifths","sixth sixths","seventh sevenths","eighth eighths","ninth ninths","tenth tenths"],
     "ru":["вторая вторых половина","третья третьих треть","четвёртая четвёртых четвертая четвертых четверть","пятая пятых","шестая шестых","седьмая седьмых","восьмая восьмых","девятая девятых","десятая десятых"],
     "de":["halb hälfte","drittel","viertel","fünftel","sechstel","siebtel","achtel","neuntel","zehntel"]}


def tables(lang):
    small=SMALL[lang].split()
    tens=TENS[lang].split()
    result={name:i for i,name in enumerate(small)}
    if lang=="ru":
        result.update(одна=1,две=2,нуль=0)
    if lang=="de":
        result.update(ein=1,eine=1)
    for i,t in enumerate(tens,2):
        result[t]=i*10
        for j in range(1,10):
            name=(("ein" if j==1 else small[j])+"und"+t if lang=="de" else t+" "+small[j])
            result[name]=i*10+j
    base=list(result.items())
    for i in range(1,10):
        hundred={"ru":"сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот".split()[i-1],
                 "en":small[i]+" hundred","de":("ein" if i==1 else small[i])+"hundert"}[lang]
        result[hundred]=100*i
        for name,value in base:
            if value:
                result[hundred+("" if lang=="de" else " ")+name]=100*i+value
    return result,{word:i for i,words in enumerate(DEN[lang],2) for word in words.split()}


LEX={lang:tables(lang) for lang in SMALL}


def normalize(text,lang):
    s=text.lower().strip().rstrip(".!?").replace("−","-").replace("×","*").replace("÷","/")
    s=re.sub(r"(?<=[a-z])-(?=[a-z])"," ",s)
    s=re.sub(r"(?<=\d),(?=\d)",".",s)
    s=re.sub(r"[,;]"," ",s)
    s=" ".join(s.split())
    if lang=="en":
        s=s.replace("hundred and ","hundred ").replace("a half","one half")
    for term,symbol in OPS[lang].items():
        s=re.sub(r"\b"+term+r"\b"," "+symbol+" ",s)
    words=re.sub(r"([+*/=%.()-])",r" \1 ",s).split()
    nums,den=LEX[lang]
    parts=[]
    i=0
    while i<len(words):
        word=words[i]
        if word in den:
            if not parts or parts[-1] in "+-*/=(":
                parts.append("1")
            if not parts[-1].isdigit():
                return None
            parts.extend(["/",str(den[word])])
        elif word.isascii() and (word.isdigit() or word in "+-*/=%.()"):
            parts.append(word)
        else:
            for n in range(min(4,len(words)-i),0,-1):
                key=" ".join(words[i:i+n])
                if key in nums:
                    parts.append(str(nums[key]))
                    i+=n-1
                    break
            else:
                return None
        i+=1
    if not any(w.isdigit() for w in parts) or any(a.isdigit() and b.isdigit() for a,b in zip(parts,parts[1:])):
        return None
    return "".join(parts)

"""Fixed report writing instructions, independent of transcript content."""

GENERAL_STYLE = (
    "Write complete, concise sentences, not disconnected keywords. "
    "Use one independently supported idea per note. Keep the subject and verb clear. "
    "Remove verbal fillers and redundant repetition without changing meaning. "
    "Make titles informative and distinct from the body; avoid generic headings. "
    "Preserve negation, uncertainty, conditions, alternatives and corrections. "
    "Distinguish what was reported, proposed, agreed and left unresolved. "
    "Do not turn a question, possibility or future intention into an established fact. "
    "Resolve pronouns only when the cited text unambiguously identifies the referent. "
    "Keep technical terms and quoted identifiers intact. "
    "Do not add explanations, conclusions or facts from general knowledge."
)

TURKISH_STYLE = (
    "Türkçe raporda doğal, sade ve kurallı Türkçe kullan. "
    "Cümleleri mümkün olduğunca özne, nesne ve yüklem ilişkisi anlaşılır biçimde kur. "
    "Bağlam gerektirmedikçe devrik ve eksiltili cümlelerden, gereksiz edilgenlikten ve İngilizce çeviri kalıplarından kaçın. "
    "Türkçe ekleri, özel adları ve noktalama işaretlerini özenle kullan. "
    "Birbirini yineleyen ifadeleri azalt; ancak gerekçe, koşul ve istisnaları koru. "
    "Kesin olmayan bir öneriyi karar gibi yazma; olumsuzluğu olumluya çevirme. "
    "Kimin ne söylediği belirsizse kişi adı uydurma. "
    "Başlık kısa, açıklama kendi başına anlaşılabilir olsun."
)


def style_instruction(language):
    """Only fixed application strings are promoted to system instructions."""
    normalized = str(language).strip().casefold()
    if normalized in ('tr', 'tr-tr', 'turkish', 'türkçe', 'turkce'):
        return GENERAL_STYLE + ' ' + TURKISH_STYLE
    return GENERAL_STYLE

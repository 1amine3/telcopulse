"""Phrases modèles de plaintes clients (darija, français, arabe).

Chaque phrase peut contenir des emplacements remplis au moment du tirage :
    {ville}   nom de la ville du client (dans l'écriture de la langue)
    {montant} montant en MAD (10, 20, 50, 100, 200)
    {jours}   nombre de jours (2 à 7)

Clés de langue : "darija" (arabizi latin + écriture arabe), "fr", "ar" (arabe standard).
Catégories : reseau, facture, recharge, internet_lent, service_client.
"""

CITY_NAMES = {
    "Casablanca": {"darija": "Casa", "fr": "Casablanca", "ar": "الدار البيضاء"},
    "Rabat": {"darija": "Rbat", "fr": "Rabat", "ar": "الرباط"},
    "Fès": {"darija": "Fas", "fr": "Fès", "ar": "فاس"},
    "Marrakech": {"darija": "Mrraksh", "fr": "Marrakech", "ar": "مراكش"},
    "Tanger": {"darija": "Tanja", "fr": "Tanger", "ar": "طنجة"},
    "Agadir": {"darija": "Agadir", "fr": "Agadir", "ar": "أكادير"},
}

TEMPLATES = {
    "reseau": {
        "darija": [
            "réseau makaynch f {ville} men lbareh",
            "kol mara kan3ayet katqte3 lmoukalama",
            "f dar ma kayjinich réseau, khassni nkhrej l zen9a bach nhder",
            "3ndi {jours} iyam bla réseau, chno kayn?",
            "الريزو مكاينش فالدار، عييت",
            "المكالمات كيتقطعو بزاف هاد الأيام",
            "f {ville} réseau dima tayeh, ma kan9derch nkhdem",
        ],
        "fr": [
            "Pas de réseau à {ville} depuis hier soir.",
            "Mes appels coupent sans arrêt, c'est inadmissible.",
            "Aucune couverture chez moi, je dois sortir pour téléphoner.",
            "Le réseau est indisponible depuis {jours} jours dans mon quartier.",
            "Mes correspondants ne m'entendent pas, la qualité d'appel est très mauvaise.",
        ],
        "ar": [
            "لا توجد تغطية للشبكة في {ville} منذ أمس.",
            "المكالمات تنقطع باستمرار.",
            "الشبكة غير متوفرة في حيي منذ {jours} أيام.",
            "جودة المكالمات سيئة جدا ولا يسمعني أحد.",
        ],
    },
    "facture": {
        "darija": [
            "la facture jat ghalia bzaf had chher",
            "khlsouni {montant} dh w ana ma sta3meltch",
            "3lach zadouli f la facture bla ma ngoul lihom?",
            "شنو هاد الفاتورة؟ غالية بزاف",
            "9t3ou liya flous men l compte bla sabab",
            "ana f l'offre dyal {montant} dh w jatni facture kter",
        ],
        "fr": [
            "Ma facture de ce mois est anormalement élevée.",
            "On m'a prélevé {montant} MAD sans aucune explication.",
            "Je suis facturé pour un service que je n'ai jamais demandé.",
            "Ma facture ne correspond pas à l'offre que j'ai souscrite.",
            "Je demande le remboursement d'un double prélèvement de {montant} MAD.",
        ],
        "ar": [
            "فاتورة هذا الشهر مرتفعة بشكل غير مبرر.",
            "تم اقتطاع {montant} درهم من حسابي دون سبب.",
            "أطالب باسترجاع المبلغ المقتطع خطأ.",
            "الفاتورة لا تطابق العرض الذي اشتركت فيه.",
        ],
    },
    "recharge": {
        "darija": [
            "chargit b {montant} dh w ma tzadouch f solde",
            "recharge ma dkhlatch, chno ndir?",
            "l code dyal recharge kayqoulia ghalat",
            "شارجيت ب {montant} درهم والرصيد ما تبدلش",
            "solde kaysali bzerba, chargit lbareh w sala",
            "darte *3 w ma khdamch liya l pass",
        ],
        "fr": [
            "J'ai rechargé {montant} MAD mais mon solde n'a pas bougé.",
            "Le code de recharge est refusé alors qu'il est neuf.",
            "Mon crédit disparaît beaucoup trop vite.",
            "Le pass internet acheté n'a jamais été activé.",
            "Recharge de {montant} MAD débitée mais non créditée.",
        ],
        "ar": [
            "قمت بتعبئة رصيدي بمبلغ {montant} درهم ولم يُضف إلى حسابي.",
            "رمز التعبئة مرفوض رغم أنه جديد.",
            "الرصيد ينفد بسرعة كبيرة.",
            "اشتريت باقة إنترنت ولم يتم تفعيلها.",
        ],
    },
    "internet_lent": {
        "darija": [
            "internet t9il bzaf, ma kayt7ellch hta video",
            "la 4G ma khdamach f {ville}",
            "connexion kat9te3 kol chwiya",
            "الأنترنيت ثقيل بزاف هاد السيمانة",
            "data kaysaliw bzerba w internet ma khdamch mzyan",
            "{jours} iyam w internet ta7 bzaf, ma kan9derch nkhdem men dar",
        ],
        "fr": [
            "Internet est extrêmement lent depuis plusieurs jours.",
            "La 4G ne fonctionne pas à {ville}.",
            "La connexion se coupe toutes les cinq minutes.",
            "Impossible de regarder une vidéo, le débit est catastrophique.",
            "Mon forfait data est consommé alors que je n'utilise presque pas internet.",
        ],
        "ar": [
            "الإنترنت بطيء جدا منذ عدة أيام.",
            "شبكة الجيل الرابع لا تعمل في {ville}.",
            "الاتصال بالإنترنت ينقطع باستمرار.",
            "لا أستطيع مشاهدة أي فيديو بسبب ضعف الصبيب.",
        ],
    },
    "service_client": {
        "darija": [
            "3ayet l service client 3 merrat w ta wa7ed ma jawbni",
            "tsennit nos sa3a f telephone w qta3ou 3liya",
            "l agence dyal {ville} ma bghawch y3awnouni",
            "عيطت للسيرفيس كليان وحتى واحد ما جاوبني",
            "golt lihom l mochkil {jours} merrat w walou",
            "bghit nfssekh l abonnement w ma bghawch",
        ],
        "fr": [
            "Impossible de joindre le service client.",
            "J'ai attendu une heure au téléphone avant d'être raccroché.",
            "L'agence de {ville} a refusé de traiter ma demande.",
            "J'ai signalé ce problème {jours} fois sans aucune réponse.",
            "Je souhaite résilier mon abonnement, personne ne me répond.",
        ],
        "ar": [
            "لا أستطيع التواصل مع خدمة العملاء.",
            "انتظرت ساعة على الهاتف ثم انقطع الاتصال.",
            "رفضت وكالة {ville} معالجة طلبي.",
            "أبلغت عن المشكلة {jours} مرات دون أي رد.",
            "أريد إلغاء اشتراكي ولا أحد يجيبني.",
        ],
    },
}


def count_templates() -> int:
    return sum(len(p) for langs in TEMPLATES.values() for p in langs.values())

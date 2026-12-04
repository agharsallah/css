from sign_api.composers import create
from sign_api.composers.base import words
from sign_api.models import RecognizedSign
from sign_api.settings import ComposerSettings
from sign_api.vocabulary import Sign, Vocabulary


def s(gloss, text, kind="sign"):
    return RecognizedSign(gloss=gloss, text=text, kind=kind, confidence=0.9, start_ms=0, end_ms=1)


VOCAB = Vocabulary([Sign("ICH", "ich")])


def test_letters_and_digits_are_joined():
    signs = [s("M", "M", "letter"), s("U", "U", "letter"), s("FRANCHISE", "Franchise"), s("3", "3", "number"),
             s("0", "0", "number"), s("0", "0", "number")]
    assert words(signs) == [("spelled", "Mu"), ("sign", "Franchise"), ("number", "300")]


def test_template_sentence_and_question_mark():
    comp = create(ComposerSettings(name="template"), VOCAB)
    text, warnings = comp.compose([s("ICH", "ich"), s("FRANCHISE", "Franchise"), s("WECHSELN", "wechseln"),
                                   s("WANN", "wann")])
    assert text == "Ich Franchise wechseln wann?"
    assert warnings == []


def test_unknown_sign_is_marked():
    comp = create(ComposerSettings(name="template"), VOCAB)
    unknown = RecognizedSign(gloss="?", confidence=0.1, start_ms=0, end_ms=1)
    assert comp.compose([s("ICH", "ich"), unknown])[0] == "Ich …"
    assert comp.compose([unknown])[0] == ""


def test_apertus_composer_falls_back_to_template_when_the_gateway_fails():
    comp = create(ComposerSettings(name="apertus"), VOCAB)

    class Broken:
        def ask(self, *_a, **_k):
            raise RuntimeError("down")

    comp._client = Broken()
    text, warnings = comp.compose([s("ICH", "ich"), s("FRANCHISE", "Franchise")])
    assert text == "Ich Franchise."
    assert warnings and "template" in warnings[0]

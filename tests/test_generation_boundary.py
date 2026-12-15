"""Q04 adversarial structural checks, not a semantic judgement or live API."""
from dataclasses import replace
from unittest import TestCase
from generation import Claim, GenerationError, GenerationResult, validate_result_evidence
from local_rag import Chunk
from test_table_context import make

class GenerationBoundaryTests(TestCase):
    def test_multisource_and_abstention(self):
        a=Chunk("a","a.txt","a"*64,1,0,2,"۱۲")
        b=Chunk("b","b.txt","b"*64,1,0,2,"۳۴")
        result=GenerationResult("fixture","test","answered",(Claim("۱۲ و ۳۴",(a,b)),),"generative")
        self.assertIs(validate_result_evidence(result,(a,b)),result)
        abstain=replace(result,status="no_evidence",claims=())
        self.assertIs(validate_result_evidence(abstain,()),abstain)
        for claims in ((Claim("۱۲ و ۳۴",(a,replace(b,id="invented"))),),
                       (Claim("۱۲",(replace(a,quote="۹۹"),)),),
                       (Claim("۱۲",(a,a)),),
                       (Claim("۱۲",()),)):
            with self.assertRaises(GenerationError):
                validate_result_evidence(replace(result,claims=claims),(a,b))
        with self.assertRaises(GenerationError):
            validate_result_evidence(replace(result,mode="extractive"),(a,b))
        with self.assertRaises(GenerationError):
            validate_result_evidence(replace(result,status="no_evidence"),(a,b))

    def test_table_pair_and_injected_locator(self):
        header,first,second=make()
        valid=GenerationResult("fixture","test","answered",(Claim(second.quote,(second,header)),),"extractive")
        self.assertIs(validate_result_evidence(valid,(first,second,header)),valid)
        for citations in ((second,), (header,), (second,replace(header,line=99))):
            with self.assertRaises(GenerationError):
                validate_result_evidence(replace(valid,claims=(Claim(second.quote,citations),)),(first,second,header))

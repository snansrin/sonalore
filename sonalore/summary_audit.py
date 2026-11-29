"""Aggregate human-reviewed summary quality without copying claim text."""
from collections import Counter


def audit_claims(items):
    """Rows are independent human annotations: supported, contradicted, uncertain.
    Optional decision_error flags an incorrectly presented decision or task.
    No model judge and no automatic correctness inference.
    """
    if not isinstance(items,list) or not items:
        raise ValueError('İnsan denetimi kayıtları gerekli.')
    counts=Counter()
    decision_errors=0
    for item in items:
        if not isinstance(item,dict) or item.get('verdict') not in ('supported','contradicted','uncertain'):
            raise ValueError('Geçersiz insan denetimi etiketi.')
        if 'decision_error' in item and type(item['decision_error']) is not bool:
            raise ValueError('Geçersiz karar hata işareti.')
        counts[item['verdict']]+=1
        decision_errors+=item.get('decision_error',False)
    total=len(items)
    return dict(reviewed_claims=total,supported=counts['supported'],contradicted=counts['contradicted'],
                uncertain=counts['uncertain'],decision_errors=decision_errors,
                supported_fraction=counts['supported']/total,minimum_100_reviewed=total>=100,
                human_review_only=True)

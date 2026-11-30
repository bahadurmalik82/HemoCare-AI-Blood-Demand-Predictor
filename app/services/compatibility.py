"""Blood group compatibility (red blood cell rules).

Standard ABO/Rh rules: O- can give to everyone, AB+ can receive from
everyone. These rules are for red blood cells, which is what HemoCare
predicts demand for.
"""

BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']

# Donor group -> recipient groups it can give red cells to.
DONOR_TO_RECIPIENTS = {
    'O-': ['O-', 'O+', 'A-', 'A+', 'B-', 'B+', 'AB-', 'AB+'],
    'O+': ['O+', 'A+', 'B+', 'AB+'],
    'A-': ['A-', 'A+', 'AB-', 'AB+'],
    'A+': ['A+', 'AB+'],
    'B-': ['B-', 'B+', 'AB-', 'AB+'],
    'B+': ['B+', 'AB+'],
    'AB-': ['AB-', 'AB+'],
    'AB+': ['AB+'],
}


def can_donate(donor_group, recipient_group):
    """True if a donor of donor_group can give red cells to recipient_group."""
    return recipient_group in DONOR_TO_RECIPIENTS.get(donor_group, [])


def compatible_recipients(donor_group):
    """Blood groups that can receive red cells from donor_group."""
    return list(DONOR_TO_RECIPIENTS.get(donor_group, []))


def compatible_donors(recipient_group):
    """Blood groups that can give red cells to recipient_group."""
    return [g for g in BLOOD_GROUPS if can_donate(g, recipient_group)]

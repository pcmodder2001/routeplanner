"""Starting text for the line-tests help boxes.

The page reads from the database after this is seeded. Later edits on the
page replace these words, so this list is only the first copy.
"""

import re

from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe


def format_flow_html(value, links=None):
    """Turn job notes into steps and bullets.

    A blank line starts the next step. A line that starts with "- " is a
    bullet under the step above it. A line that is only a fault-page name
    becomes a link to that page.
    """
    text = (value or '').replace('\r\n', '\n').strip()
    if not text:
        return ''
    blocks = []
    for chunk in re.split(r'\n\s*\n', text):
        blocks.extend(_blocks_in_chunk(chunk))

    paragraph_count = sum(1 for kind, _ in blocks if kind == 'text')
    if paragraph_count < 2:
        return mark_safe(''.join(_block_html(kind, payload, links) for kind, payload in blocks))

    steps = []
    current = None
    for kind, payload in blocks:
        if kind == 'text':
            if current:
                steps.append(current)
            current = {'text': payload, 'lists': []}
        elif current is None:
            current = {'text': '', 'lists': [payload]}
        else:
            current['lists'].append(payload)
    if current:
        steps.append(current)

    items = []
    for step in steps:
        inner = _linked_text(step['text'], links) if step['text'] else ''
        for bullet_list in step['lists']:
            inner += _list_html(bullet_list, links)
        items.append(format_html('<li>{}</li>', mark_safe(inner)))
    return format_html('<ol class="test-steps">{}</ol>', mark_safe(''.join(items)))


def _blocks_in_chunk(chunk):
    blocks = []
    text = []
    bullets = []

    def flush_text():
        if text:
            blocks.append(('text', ' '.join(text)))
            text.clear()

    def flush_bullets():
        if bullets:
            blocks.append(('list', list(bullets)))
            bullets.clear()

    for line in chunk.split('\n'):
        line = line.strip()
        if not line:
            continue
        if line.startswith('- ') or line.startswith('• '):
            flush_text()
            bullets.append(line[2:].strip() if line.startswith('- ') else line[1:].strip())
        else:
            flush_bullets()
            text.append(line)
    flush_text()
    flush_bullets()
    return blocks


def _list_html(items, links=None):
    lis = ''.join(f'<li>{_linked_text(item, links)}</li>' for item in items if item)
    return f'<ul class="test-points">{lis}</ul>'


def _block_html(kind, payload, links=None):
    if kind == 'list':
        return _list_html(payload, links)
    return f'<p>{_linked_text(payload, links)}</p>'


def _linked_text(text, links):
    """Link a line when the whole line is a fault-page name."""
    href = (links or {}).get(' '.join((text or '').split()).casefold())
    if not href:
        return str(escape(text))
    return str(format_html('<a class="test-fault-link" href="{}">{}</a>', href, text))

LINE_TEST_CARDS = [
    {
        'slug': 'dc-voltage',
        'group': 'tests',
        'swatch': 'test-dc',
        'sort_order': 10,
        'button': 'DC voltage',
        'title': 'DC voltage',
        'summary': 'Good target: below 4 V',
        'facts': [
            ('Fault', 'Battery contact'),
            ('Likely cause', 'In contact with another working line. Damaged cable, wet joint, lid or door crushing pairs (overhead or underground), scrap wire on the MDF, or the customer’s own equipment.'),
            ('Location', 'Exchange to the customer’s premises. Likely outside if the customer only has one working line.'),
            ('Find it', 'PQT, SET, multimeter on voltage, RFL bridge when battery is on one leg only.'),
            ('Note', 'The colour key allows below 4 V. The PQT guide treats under 3 V as the good target.'),
        ],
    },
    {
        'slug': 'ac-voltage',
        'group': 'tests',
        'swatch': 'test-ac',
        'sort_order': 20,
        'button': 'AC voltage',
        'title': 'AC voltage',
        'summary': 'Good target: 0 V',
        'facts': [
            ('Fault', 'Mains contact'),
            ('Likely cause', 'Exchange or DSLAM mains leakage, or the customer’s own equipment.'),
            ('Location', 'Exchange to the customer’s premises.'),
            ('Find it', 'PQT, SET, multimeter on voltage.'),
        ],
    },
    {
        'slug': 'ir-ab',
        'group': 'tests',
        'swatch': 'test-ir',
        'sort_order': 30,
        'button': 'Insulation A–B',
        'title': 'Insulation resistance A–B',
        'summary': 'Good target: above 1 MΩ, ideally over 100 MΩ for broadband',
        'facts': [
            ('Fault', 'Loop or rectified loop'),
            ('Likely cause', 'Damaged cable, wet joint or termination, lid or door crushing pairs (internal or external, overhead or underground), scrap wire on the MDF, faulty NTE, or the customer’s own equipment or wiring.'),
            ('Location', 'Exchange to the customer’s premises.'),
            ('Find it', 'PQT, SET, multimeter on insulation resistance A–B, TDR.'),
            ('Note', 'If a rectified loop is detected but A–B is still over 1 MΩ, reverse the A and B leads and retest.'),
        ],
    },
    {
        'slug': 'ir-ae',
        'group': 'tests',
        'swatch': 'test-ire',
        'sort_order': 40,
        'button': 'Insulation A–E / B–E',
        'title': 'Insulation resistance A–E / B–E',
        'summary': 'Good target: above 1 MΩ. The PQT guide treats over 5 MΩ as the pass.',
        'facts': [
            ('Fault', 'Earth contact'),
            ('Likely cause', 'In contact with another working line, or a line still connected to the exchange. Damaged cable, wet joint or termination, lid or door crushing pairs, scrap wire on the MDF, faulty NTE, or the customer’s own equipment or wiring.'),
            ('Location', 'Exchange to the customer’s premises.'),
            ('Find it', 'PQT, SET, multimeter on insulation resistance A–E and B–E, RFL bridge when earth is on one leg only.'),
        ],
    },
    {
        'slug': 'cap-balance',
        'group': 'tests',
        'swatch': 'test-cap',
        'sort_order': 50,
        'button': 'Capacitive balance',
        'title': 'Capacitive balance A–E / B–E',
        'summary': 'Good target: A leg and B leg within 4 nF of each other',
        'facts': [
            ('Fault', 'Unbalanced pair, one leg disconnected, contact with a non-working pair, a D-side-only fault, a split pair, HR, split leg, or a bridge tap.'),
            ('Likely cause', 'Damaged cable or joint, poor or corroded termination (internal or external, overhead or underground), faulty NTE, or the customer’s own equipment or wiring.'),
            ('Location', 'Exchange to the customer’s premises.'),
            ('Find it', 'PQT, SET, multimeter on capacitance, TDR.'),
            ('Note', 'A single-ended test only measures from where you are standing to the open end, so the distance will be much shorter than the PQT length.'),
        ],
    },
    {
        'slug': 'res-balance',
        'group': 'tests',
        'swatch': 'test-res',
        'sort_order': 60,
        'button': 'Resistive balance',
        'title': 'Resistive balance / leg resistance',
        'summary': 'Good target: A leg and B leg within 4 Ω. Colour key also allows balance under 5 Ω. Aim for under 4 Ω for the length. Loop resistance should equal A-leg plus B-leg.',
        'facts': [
            ('Fault', 'HR (high resistance). One leg of the pair is higher resistance than the other. The higher leg is the faulty one.'),
            ('Likely cause', 'Damaged cable or joint, poor or corroded termination (internal or external, overhead or underground), one leg disconnected, faulty NTE, or the customer’s own premises or wiring.'),
            ('Location', 'Exchange to the customer’s premises.'),
            ('Find it', 'PQT and HR Detect. Then TDR for the distance. A single-ended test shows resistive balance as NA, so do not complete the job on a SET.'),
            ('How to run HR Detect', 'This is double-ended, the same as a PQT. The far end has to be a pair bunched to earth. That is either RUE, or you loop A and B and connect them to a known earth. On the EXFO: Copper Test, then HR Detect (Delta R). Set Job ID to none and set where you are testing from. With no FED, choose Manual RUE for a fast 2-loop test. If you bunched the pair yourself, choose Bunched Pairs to Earth. Press Start.'),
            ('Note', 'A good pair is balanced and low for the distance. HR Detect only tells you that high resistance is there. Use the TDR to measure how far away it is.'),
        ],
    },
    {
        'slug': 'earth',
        'group': 'tests',
        'swatch': 'test-earth',
        'sort_order': 70,
        'button': 'Earth resistance',
        'title': 'Earth resistance',
        'summary': 'Good target: RUE below 15 kΩ, FED below 10 kΩ',
        'facts': [
            ('Fault', 'Not a line fault. The reading is the earth you are using.'),
            ('Likely cause', 'Faulty earth lead or clip, or a poor earth on the EXFO MAX or Tempo FED.'),
            ('Location', 'The EXFO MAX, or the Tempo FED if it is connected.'),
            ('Find it', 'PQT, SET, the earth test, and AC balance. Check capacitance A–E and B–E against the distance. If the reading is low and the cable is known to run much further, the HHT earth is the likely problem. If the distance looks about right, check the FED earth lead.'),
            ('Note', 'A few ohms is a solid earth. A poor or inconsistent earth fails the PQT. On a single-ended test the earth resistance shows as NA, and an earth problem can show as Earth Warning, CapRatio.'),
        ],
    },
    {
        'slug': 'ac-balance',
        'group': 'tests',
        'swatch': 'test-acbal',
        'sort_order': 80,
        'button': 'AC balance',
        'title': 'AC balance',
        'summary': 'Good target: above 55 dB, 60 dB or over for broadband',
        'facts': [
            ('Fault', 'Poor broadband sync, drops out of sync, high error count. Also HR, a split pair, or contact with a non-working pair.'),
            ('Likely cause', 'Damaged cable or joint, poor or corroded termination (internal or external, overhead or underground), poorly twisted pairs, or the customer’s own equipment or wiring.'),
            ('Location', 'Exchange to the customer’s premises.'),
            ('Find it', 'PQT, SET, AC balance test.'),
            ('Note', 'Anything over 90 dB is either a very short line with extremely good balance, or a poor earth on the EXFO MAX.'),
        ],
    },
    {
        'slug': 'insertion-loss',
        'group': 'tests',
        'swatch': 'test-loss',
        'sort_order': 90,
        'button': 'Insertion loss',
        'title': 'Insertion loss',
        'summary': 'Good target: about 2 dB per km',
        'facts': [
            ('Fault', 'Poor broadband sync, drops out of sync, high error count.'),
            ('Likely cause', 'Poor AC balance.'),
            ('Location', 'Exchange to the customer’s premises.'),
            ('Find it', 'There is no separate locate test. If it fails, check the TDR distance and the capacitance. The distance should be in the same ballpark as the loss worked out at 1.6 dB per km, against about 2 dB per km on the PQT guide. It does not have to match exactly.'),
            ('Note', 'Judge a very short line (under 0.1 km) and a long line (over 5 km) against that figure. High loss is also an attenuation fail on a GEA test.'),
        ],
    },
    {
        'slug': 'wb-noise',
        'group': 'tests',
        'swatch': 'test-wb',
        'sort_order': 100,
        'button': 'WB impulsive noise',
        'title': 'WB impulsive noise',
        'summary': 'Good target: zero. A low number is acceptable. Thousands is not.',
        'facts': [
            ('Fault', 'Poor broadband sync, drops out of sync, high error count.'),
            ('Likely cause', 'DSLAM, if the EXFO is nearby while the test runs. Poor AC balance, HR, testing towards the customer’s kit while it is still connected to the NTE, or electrical interference.'),
            ('Location', 'DSLAM to the customer’s premises.'),
            ('Find it', 'PQT, WB impulse noise. Test towards a disconnection. Test at the customer, looking back towards the PCP or DSLAM. Do not test at the MDF or DSLAM, the result will be poor. Compare spare pairs on a short length to help place the fault.'),
            ('Note', 'The count should be zero. The dBm figure is on PSD noise.'),
        ],
    },
    {
        'slug': 'psd-noise',
        'group': 'tests',
        'swatch': 'test-psd',
        'sort_order': 110,
        'button': 'PSD noise',
        'title': 'PSD noise',
        'summary': 'Good target: −30 dBm or lower is a PQT pass. −60 dBm is silence. −29.9 to −25 dBm is an amber pass and the noise is hitting the service. Worse than −25 dBm is a PQT fail. Ideally −35 dBm or lower.',
        'facts': [
            ('Fault', 'Poor broadband sync, drops out of sync, high error count, cable fill (wideband). A fail can be a split pair. High wideband noise is crosstalk or interference, and it tells you whether the pair is fit for broadband.'),
            ('Likely cause', 'Pair quality and how close it sits to other pairs. More broadband pairs in the cable raise the noise. Urban routes are noisier than rural ones. Testing closer to the DSLAM is noisier. Also a DSLAM if the EXFO is nearby while the test runs, poor AC balance, HR, testing towards the customer’s kit while it is still on the NTE, or interference from other broadband pairs in the same cable.'),
            ('Location', 'DSLAM to the customer’s premises.'),
            ('Find it', 'Copper Test, then WB PSD Noise. Read the RMS noise value. PQT and SET as well.'),
            ('Note', 'A lower number (a bigger minus) is quieter. Test towards a disconnection, at the customer looking back towards the PCP or DSLAM. Do not test at the MDF or DSLAM. Compare spare pairs on a short length to help place the fault.'),
        ],
    },
    {
        'slug': 'copper-repair',
        'group': 'job_type',
        'swatch': 'test-job',
        'sort_order': 200,
        'button': 'Copper repair',
        'title': 'Copper repair',
        'summary': 'Prove the voice line. Dial tone and LTOK are part of this job.',
        'facts': [
            ('What it is', 'A voice line. You are testing tone, the pair and the quality.'),
            ('Tests', 'PQT from the NTE or POI. A clear dial tone. FastTest LTOK.'),
            ('Far end', 'PQT to RUE, or PQT to FED. FED can stand in for RUE on a copper repair.'),
            ('Not this job', 'There is no VDSL closeout and no GEA. Do not complete the job on a SET.'),
            (
                'Field guides',
                '- Finding a new copper E side\n'
                '- Finding a spare pair from DP\n'
                '\n'
                'please click on the relevant guide to show more details.',
            ),
        ],
    },
    {
        'slug': 'fttc-repair',
        'group': 'job_type',
        'swatch': 'test-job',
        'sort_order': 210,
        'button': 'FTTC / OGEA',
        'title': 'FTTC / OGEA repair',
        'summary': 'Prove the copper pair to the cabinet, then the VDSL service.',
        'facts': [
            ('What it is', 'Fibre to the cabinet. An FTTC fault is an OGEA repair on the planner. The service is VDSL, not a phone line.'),
            ('Tests', 'PQT from the NTE or POI. A VDSL closeout test on PPP/DHCP. GEA FastTest with no fault found.'),
            ('Far end', 'PQT to RUE, or PQT to FED. FED can stand in for RUE on FTTC.'),
            ('Not this job', 'Do not look for a dial tone or an LTOK. Do not complete the job on a SET.'),
            (
                'Field guides',
                '- Finding a new copper E side\n'
                '- Finding a spare pair from DP\n'
                '\n'
                'please click on the relevant guide to show more details.',
            ),
        ],
    },
    {
        'slug': 'sogea-repair',
        'group': 'job_type',
        'swatch': 'test-job',
        'sort_order': 220,
        'button': 'SOGEA repair',
        'title': 'SOGEA repair',
        'summary': 'Data only. There is no dial tone on this job.',
        'facts': [
            ('What it is', 'A data line. The copper pair still has to pass, then you prove the broadband.'),
            ('Tests', 'PQT to FED from the NTE or POI. A VDSL closeout test on PPP/DHCP. GEA FastTest.'),
            ('Not this job', 'Do not prove a dial tone or run an LTOK. A PQT to RUE is not the SOGEA test. Do not complete the job on a SET.'),
            (
                'Field guides',
                '- Finding a new fibre E side\n'
                '- Finding a spare pair from DP\n'
                '\n'
                'please click on the relevant guide to show more details.',
            ),
        ],
    },
    {
        'slug': 'install',
        'group': 'job_type',
        'swatch': 'test-job',
        'sort_order': 230,
        'button': 'Install',
        'title': 'Install',
        'summary': 'A provide, rather than a repair.',
        'facts': [
            ('What it is', 'Add the steps for an install here.'),
        ],
    },
    {
        'slug': 'managed-install',
        'group': 'job_type',
        'swatch': 'test-job',
        'sort_order': 240,
        'button': 'Managed install',
        'title': 'Managed install',
        'summary': 'A managed provide.',
        'facts': [
            ('What it is', 'Add the steps for a managed install here.'),
            (
                'Field guides',
                '- Finding a new fibre E side\n'
                '- Finding a spare pair from DP\n'
                '\n'
                'please click on the relevant guide to show more details.',
            ),
        ],
    },
    {
        'slug': 'sogea-sim',
        'group': 'job_type',
        'swatch': 'test-job',
        'sort_order': 250,
        'button': 'SOGEA SIM',
        'title': 'SOGEA SIM',
        'summary': 'A SOGEA SIM provide.',
        'facts': [
            ('What it is', 'Add the steps for a SOGEA SIM here.'),
            (
                'Field guides',
                '- Finding a new fibre E side\n'
                '- Finding a spare pair from DP\n'
                '\n'
                'please click on the relevant guide to show more details.',
            ),
        ],
    },
    {
        'slug': 'before-you-test',
        'group': 'on_job',
        'swatch': 'test-job',
        'sort_order': 300,
        'button': 'Before you test',
        'title': 'Before you test',
        'summary': 'Benchmark before you change anything.',
        'facts': [
            ('Speak to the end user', 'They know the fault, and they should hear how it is going.'),
            ('Benchmark', 'Test at the NTE, the POI, or the last point you can reach before you change anything.'),
            ('Both ways', 'Test the E side and the D side.'),
            ('Look at it', 'If it looks wrong, it might be. Use the correct test adapter for that part of the network.'),
            ('Note', 'Every time you work on the network you can change how the line tests. Do not assume the first result still stands.'),
        ],
    },
    {
        'slug': 'reading-pqt',
        'group': 'on_job',
        'swatch': 'test-job',
        'sort_order': 310,
        'button': 'Reading a PQT',
        'title': 'Reading a PQT',
        'summary': 'Red is a critical fail. Amber means investigate, not a pass.',
        'facts': [
            ('If it will not run', 'Test from the NTE or POI, the last point you can reach. A poor or inconsistent HHT earth fails the PQT. An open pair or a disjoint will stop it running.'),
            ('If it fails', 'Check every lead. If it still fails, use the row results to fault the line and bring it up to standard.'),
            ('Amber', 'Look past the colour and read each value. A green summary can still hide an amber row, and amber can still be a line fault.'),
            ('Unsure', 'Speak to your manager or coach before you carry on.'),
        ],
    },
    {
        'slug': 'dsl-closeout',
        'group': 'on_job',
        'swatch': 'test-job',
        'sort_order': 320,
        'button': 'DSL closeout',
        'title': 'DSL closeout',
        'summary': 'Sync loss over 0 during your session is a fail.',
        'facts': [
            ('Rate', 'The max attainable rate should be higher than the profile of the service at the PCP. The actual sync speed should match the speed profile on the task.'),
            ('Port', 'The DSL port shows your service ID. It has to match the one on the task.'),
            ('Errors', 'Press Connection Summary for the OLID and the error stats. As close to zero as you can get. Keep an eye on errors that are still climbing.'),
        ],
    },
    {
        'slug': 'gea',
        'group': 'on_job',
        'swatch': 'test-job',
        'sort_order': 330,
        'button': 'GEA / FastTest',
        'title': 'GEA / FastTest',
        'summary': 'Leave the EXFO in sync while FastTest runs.',
        'facts': [
            ('Order', 'Check the PQT first. Every result should be green, because amber can still be a line fault. Then a 15-minute VDSL closeout on the EXFO, with stable sync and no errors, before you retest GEA. Run FastTest while the EXFO is still in sync, and leave it connected so it does not drop.'),
            ('Still failing', 'If the PQT is good and the closeout shows no errors, close the task with clear notes and evidence.'),
            ('Common fails', 'Attenuation too high, excessive ES or SES, NTE powered off, a low max attainable rate, or a possible HR joint.'),
        ],
    },
    {
        'slug': 'before-complete',
        'group': 'on_job',
        'swatch': 'test-job',
        'sort_order': 340,
        'button': 'Before you complete',
        'title': 'Before you complete',
        'summary': 'Pass the test only after the fault is fixed and the end user has been told.',
        'facts': [
            ('Check', 'The fault the end user reported is repaired. Good PQT from the NTE or the last point you worked. Notes are clear and complete. Photos are uploaded. The end user has been handed over, or a drop card has been left.'),
            ('Copper', 'Clear dial tone, and FastTest LTOK. No VDSL closeout and no GEA.'),
            ('FTTC, OGEA and SOGEA', 'VDSL closeout passed from the NTE or POI, and GEA shows no fault found. No dial tone and no LTOK.'),
        ],
    },
]

LINE_TEST_GROUPS = (
    ('tests', ''),
    ('job_type', 'Job type'),
    ('on_job', 'On the job'),
)


def line_test_groups(cards):
    """Group cards in page order. Empty groups are left out."""
    by_group = {}
    for card in cards:
        by_group.setdefault(card.group, []).append(card)
    return [
        {'key': key, 'label': label, 'cards': by_group[key]}
        for key, label in LINE_TEST_GROUPS
        if by_group.get(key)
    ]


METER_FAULTS = (
    'dc-voltage', 'ac-voltage', 'ir-ab', 'ir-ae', 'cap-balance',
    'res-balance', 'earth', 'ac-balance', 'insertion-loss',
    'wb-noise', 'psd-noise',
)

# Copper does not use a VDSL closeout or GEA. Those sit with FTTC and SOGEA.
LINE_TEST_JOBS = (
    {
        'slug': 'copper-repair',
        'guides': ('before-you-test', 'reading-pqt', 'before-complete'),
        'faults': METER_FAULTS,
    },
    {
        'slug': 'fttc-repair',
        'guides': ('before-you-test', 'reading-pqt', 'dsl-closeout', 'gea', 'before-complete'),
        'faults': METER_FAULTS,
    },
    {
        'slug': 'sogea-repair',
        'guides': ('before-you-test', 'reading-pqt', 'dsl-closeout', 'gea', 'before-complete'),
        'faults': METER_FAULTS,
    },
    {
        'slug': 'managed-install',
        'guides': (),
        'faults': METER_FAULTS,
    },
    {
        'slug': 'sogea-sim',
        'guides': (),
        'faults': METER_FAULTS,
    },
)

LINE_TEST_HOME = (
    'copper-repair',
    'fttc-repair',
    'sogea-repair',
    'install',
)

LINE_TEST_MENUS = {
    'install': ('managed-install', 'sogea-sim'),
}

# Fault write-ups opened from a job card. A line that is only the button
# name links here.
LINE_TEST_DETAILS = (
    {
        'slug': 'copper-new-e-side',
        'parent': 'copper-repair',
        'parents': ('copper-repair', 'fttc-repair'),
        'button': 'Finding a new copper E side',
        'title': 'Finding a new copper E side',
        'summary': 'When the working copper E side is dead or too poor, find a spare exchange-side pair at the PCP and jump it onto the customer D side.',
        'sort_order': 201,
        'facts': [
            (
                'What it is',
                'The copper E side is the exchange side of the PCP. Those pairs come in from the exchange and land on the E side frame.\n'
                '\n'
                'The D side is the distribution side. That is the cable out to the DP and the customer.\n'
                '\n'
                'A jumper in the PCP joins one E side pair to one D side pair. If the E side is open, wet, or battery-crossed, you need a different copper E side onto the same D side.\n'
                '\n'
                'This is for copper and FTTC / OGEA jobs that still use a copper E side. SOGEA is digital and does not use a copper E side — use the fibre E side guide instead.',
            ),
            (
                'When you need it',
                '- The D side tests clean from the PCP towards the customer, but the line is still dead from the exchange.\n'
                '- A PQT or SET from the PCP towards the exchange fails on the current E side.\n'
                '- You have confirmed the jumper itself is not the fault.\n'
                '- Records or the frame show a spare copper E side you can take.',
            ),
            (
                'How to find one',
                'At the PCP, identify the customer D side first and leave a clear tag on it.\n'
                '\n'
                'Confirm the current E side is the faulty leg. Lift the jumper and test the E side towards the exchange on its own.\n'
                '\n'
                'Look for a spare copper E side on the frame. Prefer a vacant pair in the same unit if you can.\n'
                '\n'
                'Before you use it:\n'
                '- Check for foreign battery or AC.\n'
                '- Check insulation resistance A-B, A-E and B-E.\n'
                '- Check continuity / loop if the far end can be looped, or compare with a known good spare.\n'
                '- Tone the pair if you need to prove which cable pair you are on.\n'
                '\n'
                'Jump the new E side onto the tagged D side. Keep the A and B the right way round.\n'
                '\n'
                'Retest from the NTE or from the PCP towards the customer. On copper, prove dial tone / LTOK. On FTTC / OGEA, prove the pair and the VDSL closeout.',
            ),
            (
                'Watch for',
                '- Do not steal a working neighbour’s E side.\n'
                '- A spare that already has battery or noise is not spare.\n'
                '- On FTTC / OGEA you still need the fibre path and tie jumper as well as a clean copper pair.\n'
                '- Update the jumper record / frame mark-up so the next engineer can follow it.',
            ),
        ],
    },
    {
        'slug': 'fibre-new-e-side',
        'parent': 'sogea-repair',
        'parents': ('sogea-repair', 'managed-install', 'sogea-sim'),
        'button': 'Finding a new fibre E side',
        'title': 'Finding a new fibre E side',
        'summary': 'When the fibre E side or tie path is dead, find a spare fibre E side at the PCP and jump it onto the customer copper D side.',
        'sort_order': 203,
        'facts': [
            (
                'What it is',
                'On SOGEA the broadband path is not copper from the exchange. The DSLAM sits in the fibre cabinet. Tie pairs bring VDSL into the PCP on the fibre E side.\n'
                '\n'
                'A jumper in the PCP joins that fibre E side to the customer copper D side.\n'
                '\n'
                'If the fibre E side has no sync or the wrong service, you need a different fibre E side onto the same D side. There is no copper E side on a SOGEA line.',
            ),
            (
                'When you need it',
                '- The copper D side passes a PQT, but the modem will not sync.\n'
                '- Sync and the service ID are missing on the current fibre E side.\n'
                '- The PCP jumper is present, but the E side port is dead or serving the wrong circuit.\n'
                '- Records show a spare fibre E / tie pair you can take.',
            ),
            (
                'How to find one',
                'At the PCP, tag the customer copper D side first.\n'
                '\n'
                'Prove the current fibre E side. Check for sync and the service ID on that E side before you change anything.\n'
                '\n'
                'If the E side is dead, look for a spare fibre E side on the frame / tie field. Prefer a vacant port in the same block if you can.\n'
                '\n'
                'Before you use it:\n'
                '- Confirm sync and the expected service ID on the spare E side.\n'
                '- Check the jumper or crimp quality on the new path.\n'
                '- Keep polarity correct when you land it on the D side.\n'
                '\n'
                'Jump the new fibre E side onto the tagged copper D side.\n'
                '\n'
                'Retest from the NTE. Prove a VDSL closeout and GEA / service as required for the job. On an install, prove the provide before you leave.',
            ),
            (
                'Watch for',
                '- Do not jump a live neighbour’s fibre E side.\n'
                '- A clean copper D side with no sync is often the tie / fibre E side, not the drop.\n'
                '- If no fibre E side has sync, the fault may be back towards the fibre cabinet, not in the PCP jumper.\n'
                '- Update the frame mark-up / records so the next engineer can follow the change.',
            ),
        ],
    },
    {
        'slug': 'copper-spare-pair-dp',
        'parent': 'copper-repair',
        'parents': (
            'copper-repair',
            'fttc-repair',
            'sogea-repair',
            'managed-install',
            'sogea-sim',
        ),
        'button': 'Finding a spare pair from DP',
        'title': 'Finding a spare pair from DP',
        'summary': 'When the drop or the working D-side pair is bad, find a spare pair at the DP and cut the customer over.',
        'sort_order': 202,
        'facts': [
            (
                'What it is',
                'The DP is the last network point before the customer drop. Pairs in the D-side cable land here, then a drop wire or UG feed runs to the house.\n'
                '\n'
                'A spare pair at the DP is an unused pair in that cable that still tests clean back to the PCP. You move the customer onto that pair when the working pair or the drop is faulty.',
            ),
            (
                'When you need it',
                '- The fault is between the DP and the customer, or the working pair is dead at the DP.\n'
                '- You have proved the PCP jumper and the E side are good.\n'
                '- Rewiring the same pair will not clear it, or the drop is damaged.\n'
                '- Pair records or a visual check show spare pairs in the DP.',
            ),
            (
                'How to find one',
                'Identify the working pair and the customer drop. Tag both before you disturb anything.\n'
                '\n'
                'From the DP, test towards the PCP on the working pair so you know which way the fault is.\n'
                '\n'
                'Pick a spare pair from the DP block or bundle. Confirm it is vacant on the frame / pair list if you have it.\n'
                '\n'
                'Test the spare before you cut anyone over:\n'
                '- Foreign battery and AC.\n'
                '- Insulation A-B, A-E and B-E.\n'
                '- Continuity back towards the PCP, or tone it out to the PCP and prove the same pair there.\n'
                '- Capacitance / length sense-check against neighbouring pairs if the reading looks odd.\n'
                '\n'
                'At the PCP, jump that spare D side onto the correct E side (or the fibre E / tie path on a broadband job).\n'
                '\n'
                'At the DP, terminate the customer drop onto the spare pair. Keep polarity correct.\n'
                '\n'
                'Retest from the NTE. Prove tone / LTOK on copper, or sync / closeout on a broadband product, before you leave.',
            ),
            (
                'Watch for',
                '- A pair that is spare at the DP but already jumpered at the PCP is not free.\n'
                '- Bridge taps are often old spares left joined. Disconnect them properly.\n'
                '- Do not leave the old drop live on the faulty pair.\n'
                '- Mark the DP and update the pair record so the change is visible next visit.',
            ),
        ],
    },
    {
        'slug': 'sogea-hr',
        'parent': 'sogea-repair',
        'button': 'HR',
        'title': 'HR',
        'summary': 'High resistance. One leg of the pair is worse than the other.',
        'sort_order': 222,
        'facts': [
            (
                'What it is',
                'HR means high resistance. A poor joint or a corroded connection in one leg of the pair.\n'
                '\n'
                '- The pair can still look acceptable and still be too poor for VDSL.\n'
                '- It is usually a joint, a crimp, or water in the cable.\n'
                '- This is usually logged as an HR fault.',
            ),
            (
                'What you see',
                '- One leg reads higher than the other. The higher leg is the faulty one.\n'
                '- Loop resistance is high for the length of the pair.\n'
                '- Sync drops, or the speed is down, then it can come back for a while.\n'
                '- Insulation can still pass. This is a bad connection in the wire, not always a short to earth.\n'
                '\n'
                'On a line that still has a phone, broadband can pick up after the phone rings, because the ring current bridges the gap. This job has no dial tone, so you will not see that.',
            ),
            (
                'Where to look',
                'Run a PQT to FED from the NTE.\n'
                '\n'
                'If the legs are out of balance, stay with the higher leg.\n'
                '\n'
                'Use HR Detect, then a TDR for the distance. The button path is on the Resistive balance card. A single-ended test shows resistive balance as NA, so do not complete the job on a SET.',
            ),
        ],
    },
    {
        'slug': 'sogea-bridge-tap',
        'parent': 'sogea-repair',
        'button': 'Bridge Tap',
        'title': 'Bridge Tap',
        'summary': 'A spare length of pair left joined on. It reflects the VDSL signal.',
        'sort_order': 223,
        'facts': [
            (
                'What it is',
                'A bridge tap is a spare length of pair joined onto the working pair, with nothing on the end.\n'
                '\n'
                'The VDSL signal runs down that spare, hits the open end, and bounces back. The echo cuts the speed and can stop sync.\n'
                '\n'
                '- These were often left in so a spare was ready for the next house.\n'
                '- A spare socket or extension in the house does the same thing.',
            ),
            (
                'What you see',
                '- The capacitance length is longer than the resistance length. The difference is the spare cable.\n'
                '- On a TDR you get a dip, then a peak. The gap between them is the length of the tap.\n'
                '- The speed is down, or sync will not hold. A short spare still matters on VDSL, because VDSL uses the higher frequencies.',
            ),
            (
                'Where to look',
                'Take the faceplate off and test from the NTE test socket. Unplug every other socket and phone.\n'
                '\n'
                'If the tap has gone, it is the customer wiring. A spare extension is the usual one.\n'
                '\n'
                'If it is still there from the test socket, it is in the network. Look for a spare pair left joined at the DP or in a joint. Moving the customer onto a different pair often clears it, because the tap can be hard to find.',
            ),
        ],
    },
    {
        'slug': 'sogea-modem-sync',
        'parent': 'sogea-repair',
        'button': 'Modem not in sync',
        'title': 'Modem not in sync',
        'summary': 'The modem is not linked to the fibre cabinet. The DSL light is off or flashing.',
        'sort_order': 224,
        'facts': [
            (
                'What it is',
                'Sync is the link between the modem and the DSLAM in the fibre cabinet. No sync means that link is down.\n'
                '\n'
                'The fault is between the router and the cabinet. It is not the customer computer or their Wi-Fi.\n'
                '\n'
                'SOGEA has no dial tone and no microfilter. A phone on this socket tells you nothing.',
            ),
            (
                'What you see',
                '- The router DSL light is flashing or off. A steady DSL light means it is in sync.\n'
                '- A VDSL closeout at the NTE does not come up.\n'
                '- The broadband light does not come on after the DSL light.',
            ),
            (
                'Where to look',
                'Test at the NTE test socket with the router unplugged and the faceplate off.\n'
                '\n'
                'If the meter syncs and shows the service ID, the pair is up. Look at the router, the lead, and the house wiring.\n'
                '\n'
                'If the meter does not sync, run a PQT to FED. A failed PQT is a pair fault, such as HR or a bridge tap.\n'
                '\n'
                'A clean PQT and still no sync means the PCP. If the fibre E side has sync and the copper D side does not, it is the tie pair.',
            ),
        ],
    },
    {
        'slug': 'sogea-pcp-tie',
        'parent': 'sogea-repair',
        'button': 'PCP Tie pair issue',
        'title': 'PCP Tie pair issue',
        'summary': 'The jumper that brings VDSL from the fibre cabinet onto the customer copper pair.',
        'sort_order': 225,
        'facts': [
            (
                'What it is',
                'Tie pairs are the copper pairs between the fibre cabinet and the PCP. The DSLAM sits in the fibre cabinet and is fed by fibre. The tie cable brings VDSL from that cabinet into the PCP.\n'
                '\n'
                'A jumper in the PCP joins the fibre E side to the customer copper D side.\n'
                '\n'
                'On SOGEA the exchange copper is not the broadband path. Newer jobs are D side only. Sync still has to be jumpered from the fibre E side onto the copper D side.',
            ),
            (
                'What you see',
                '- Sync and the service ID are on the fibre E side.\n'
                '- The copper D side has no sync, or it has the wrong service.\n'
                '- The D side can pass a PQT, and the modem still will not sync.\n'
                '- The jumper is missing, in the wrong port, reversed, or the crimp is poor.',
            ),
            (
                'Where to look',
                'At the PCP, find the fibre E side and confirm sync and the service ID.\n'
                '\n'
                'Find the copper D side for this address.\n'
                '\n'
                'The jumper should join those two. E side live and D side dead means that jumper, or the pair it lands on.\n'
                '\n'
                'If the fibre E side has no sync either, look at the tie cable back to the fibre cabinet. That is not a fault in the customer pair.',
            ),
        ],
    },
)

SOGEA_FAULT_LIST = (
    '- HR\n'
    '- Bridge Tap\n'
    '- Modem not in sync\n'
    '- PCP Tie pair issue\n'
    '\n'
    'please click on the relevant fault to show more details.'
)

COPPER_GUIDE_LIST = (
    '- Finding a new copper E side\n'
    '- Finding a spare pair from DP\n'
    '\n'
    'please click on the relevant guide to show more details.'
)

FTTC_GUIDE_LIST = COPPER_GUIDE_LIST

SOGEA_FIELD_GUIDE_LIST = (
    '- Finding a new fibre E side\n'
    '- Finding a spare pair from DP\n'
    '\n'
    'please click on the relevant guide to show more details.'
)

INSTALL_FIELD_GUIDE_LIST = SOGEA_FIELD_GUIDE_LIST

COPPER_GUIDE_SLUGS = (
    'copper-new-e-side',
    'copper-spare-pair-dp',
)

FIELD_GUIDE_SLUGS = (
    'copper-new-e-side',
    'fibre-new-e-side',
    'copper-spare-pair-dp',
)

FIELD_GUIDE_LINKS = {
    'copper-repair': COPPER_GUIDE_LIST,
    'fttc-repair': FTTC_GUIDE_LIST,
    'sogea-repair': SOGEA_FIELD_GUIDE_LIST,
    'managed-install': INSTALL_FIELD_GUIDE_LIST,
    'sogea-sim': INSTALL_FIELD_GUIDE_LIST,
}


def detail_parents(spec):
    """Job cards that should link to this detail page."""
    parents = spec.get('parents')
    if parents:
        return tuple(parents)
    parent = spec.get('parent')
    return (parent,) if parent else ()


def line_test_home(cards):
    """The four squares on the first page. Install opens another set of cards."""
    by_slug = {card.slug: card for card in cards}
    return [
        {'slug': slug, 'card': by_slug[slug]}
        for slug in LINE_TEST_HOME
        if slug in by_slug
    ]


def line_test_menu(cards, slug):
    """A card that opens more cards, such as Install."""
    child_slugs = LINE_TEST_MENUS.get(slug)
    if not child_slugs:
        return None
    by_slug = {card.slug: card for card in cards}
    parent = by_slug.get(slug)
    if parent is None:
        return None
    return {
        'slug': slug,
        'card': parent,
        'children': [by_slug[child] for child in child_slugs if child in by_slug],
    }


def line_test_parent(slug):
    """The menu or job a page sits under, when it is not on the first page."""
    for menu, children in LINE_TEST_MENUS.items():
        if slug in children:
            return menu
    for spec in LINE_TEST_DETAILS:
        if spec['slug'] == slug:
            return spec.get('parent') or (detail_parents(spec)[0] if detail_parents(spec) else None)
    return None


def line_test_detail_job(cards, slug):
    """A fault write-up page. No meter faults of its own."""
    spec = next((item for item in LINE_TEST_DETAILS if item['slug'] == slug), None)
    if spec is None:
        return None
    card = next((item for item in cards if item.slug == slug), None)
    if card is None:
        return None
    return {'slug': slug, 'card': card, 'guides': [], 'faults': []}


def detail_link_map(parent_slug):
    """Fault-page names on a job card, and the page each name opens."""
    if not parent_slug:
        return {}
    from django.urls import reverse

    from planner.models import LineTestCard

    specs = [
        spec
        for spec in LINE_TEST_DETAILS
        if parent_slug in detail_parents(spec)
    ]
    if not specs:
        return {}
    cards = {
        card.slug: card
        for card in LineTestCard.objects.filter(slug__in=[spec['slug'] for spec in specs])
    }
    links = {}
    for spec in specs:
        href = reverse('line_test_job', args=[spec['slug']])
        names = [spec['button'], spec['title']]
        card = cards.get(spec['slug'])
        if card is not None:
            names.extend([card.button_label, card.title])
        for name in names:
            key = ' '.join((name or '').split()).casefold()
            if key:
                links[key] = href
    return links


def line_test_jobs(cards):
    """Four job types, each with its own notes and the fault cards that belong there."""
    by_slug = {card.slug: card for card in cards}
    jobs = []
    for spec in LINE_TEST_JOBS:
        card = by_slug.get(spec['slug'])
        if card is None:
            continue
        jobs.append({
            'slug': spec['slug'],
            'card': card,
            'guides': [by_slug[slug] for slug in spec['guides'] if slug in by_slug],
            'faults': [by_slug[slug] for slug in spec['faults'] if slug in by_slug],
        })
    return jobs


def line_test_return_path(job, slug):
    """Page to open after saving a box, with the fault still open when one was saved."""
    from django.urls import reverse

    def job_url(name):
        return reverse('line_test_job', args=[name])

    if job:
        for spec in LINE_TEST_JOBS:
            if spec['slug'] != job:
                continue
            if slug == job:
                return job_url(job)
            if slug in spec['guides'] or slug in spec['faults']:
                return f'{job_url(job)}#{slug}'
    if any(spec['slug'] == slug for spec in LINE_TEST_JOBS):
        return job_url(slug)
    if any(spec['slug'] == slug for spec in LINE_TEST_DETAILS):
        return job_url(slug)
    return reverse('line_tests')

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from datetime import date
from decimal import Decimal

from planner.bulk_parse import (
    build_location,
    extract_uk_postcode,
    format_revisit_note,
    jin_to_reference,
    normalise_postcode,
    parse_bulk_jobs,
    parse_time_slot,
    parse_work_type,
)
from planner.models import Job
from planner.obas import parse_exchange_lines
from planner.payslip import parse_payslip, reconcile_payslip
from planner.contacts import contact_groups, contact_rows, seed_contact_dicts
from planner.line_help import format_flow_html
from planner.phones import canonical_tel, format_phone_display, parse_phone_lines
from planner.yorkshire import filter_yorkshire_exchanges, yorkshire_exchanges

SAMPLE = """
Jin no: YO-MY5699295
Assigned By:
Time slot: PM
Customer Name:SusanRoberts
Customer Contact No: 07850740356
Customer Alt Contact No:
Secondary Customer Alternate Contact:
Secondary Customer Contact No:
Secondary Customer Alt Contact No:
Address:Plumpton Farm,Pecket Well,Hebden Bridge,
Postcode:HX7 8QU Google Maps WAZE
Task Description:SOGEA repair l Fault at customer end
Task Name:SOGEAT2R
Tails Flag: False
Bt Siebel Order Number:4-1233192033946
Network Detail



 Watermark Photo Test
Job Details: YO-MY5699295

Jin no: B6-28745131A
Assigned By:
Time slot: PM
Customer Name:
Customer Contact No:
Customer Alt Contact No:
Secondary Customer Alternate Contact:
Secondary Customer Contact No:
Secondary Customer Alt Contact No:
Address:50, OULTON TERRACE, BRADFORD, United Kingdom, BD7 1QF
Postcode:BD7 1QF Google Maps WAZE
Task Description:SOGEA new line provide | Jumpersrequired | Managed install | Standard
Task Name:SOGEASIM
Tails Flag: False
Bt Siebel Order Number:
SOGEA new line provide | Jumpersrequired | Managed install | Standard
Network Detail


 Watermark Photo Test
"""


class BulkParseTests(SimpleTestCase):
    def test_jin_after_hyphen(self):
        self.assertEqual(jin_to_reference('YO-MY5699295'), 'MY5699295')
        self.assertEqual(jin_to_reference('B6-28745131A'), '28745131A')
        self.assertEqual(jin_to_reference('NOHYPHEN'), 'NOHYPHEN')

    def test_time_slots(self):
        self.assertEqual(parse_time_slot('PM'), Job.AppointmentType.PM)
        self.assertEqual(parse_time_slot('AM'), Job.AppointmentType.AM)
        self.assertEqual(
            parse_time_slot('ALL DAY APPOINTMENT'),
            Job.AppointmentType.ALLDAY,
        )
        self.assertEqual(
            parse_time_slot('ALL DAY APPOIMENT'),
            Job.AppointmentType.ALLDAY,
        )

    def test_location_strips_maps_noise(self):
        loc = build_location(
            'Plumpton Farm,Pecket Well,Hebden Bridge,',
            'HX7 8QU Google Maps WAZE',
        )
        self.assertEqual(
            loc,
            'Plumpton Farm,Pecket Well,Hebden Bridge, HX7 8QU',
        )

    def test_location_no_duplicate_postcode(self):
        loc = build_location(
            '50, OULTON TERRACE, BRADFORD, United Kingdom, BD7 1QF',
            'BD7 1QF Google Maps WAZE',
        )
        self.assertEqual(
            loc,
            '50, OULTON TERRACE, BRADFORD, United Kingdom, BD7 1QF',
        )

    def test_extract_postcode(self):
        self.assertEqual(extract_uk_postcode('HX7 8QU Google Maps'), 'HX7 8QU')
        self.assertEqual(
            extract_uk_postcode('50 Oulton Terrace, BD7 1QF'),
            'BD7 1QF',
        )
        self.assertEqual(normalise_postcode('hx78qu'), 'HX7 8QU')

    def test_parse_sample_pack(self):
        result = parse_bulk_jobs(SAMPLE)
        self.assertEqual(result['count'], 2)
        self.assertEqual(len(result['invalid']), 0)
        a, b = result['jobs']
        self.assertEqual(a['reference'], 'MY5699295')
        self.assertEqual(a['appointment_type'], Job.AppointmentType.PM)
        self.assertIn('HX7 8QU', a['location'])
        self.assertEqual(a['work_type'], Job.WorkType.SOGEA_REPAIR)
        self.assertEqual(a['rate'], '30.00')
        self.assertEqual(b['reference'], '28745131A')
        self.assertEqual(b['appointment_type'], Job.AppointmentType.PM)
        self.assertIn('OULTON TERRACE', b['location'])
        self.assertEqual(b['work_type'], Job.WorkType.MANAGED_INSTALL_JUMPERS)
        self.assertEqual(b['rate'], '42.00')

    def test_work_types(self):
        self.assertEqual(
            parse_work_type('SOGEA repair l Fault at customer end')['work_type'],
            Job.WorkType.SOGEA_REPAIR,
        )
        jumpers_required = parse_work_type(
            'SOGEA new line provide | Jumpersrequired | Managed install | Standard',
            'SOGEASIM',
            'SOGEASIM',
        )
        self.assertEqual(
            jumpers_required['work_type'],
            Job.WorkType.MANAGED_INSTALL_JUMPERS,
        )
        self.assertEqual(jumpers_required['rate'], '42.00')
        # Task Name SOGEA SIM / SOGEASIM → £42
        self.assertEqual(
            parse_work_type('', 'SOGEASIM', 'SOGEASIM')['work_type'],
            Job.WorkType.MANAGED_INSTALL_JUMPERS,
        )
        self.assertEqual(
            parse_work_type('', 'SOGEA SIM')['rate'],
            '42.00',
        )
        # Task Name SOGEA Manage Install wins even if description says Jumpersrequired
        manage_name = parse_work_type(
            'SOGEA new line provide | Jumpersrequired | Managed install | Standard',
            'SOGEA Manage Install',
        )
        self.assertEqual(manage_name['work_type'], Job.WorkType.MANAGED_INSTALL)
        self.assertEqual(manage_name['rate'], '22.50')
        jumpers_exist = parse_work_type(
            'SOGEA provide | Jumpers exist | Managedinstall | Standard |LTOK',
            'SOGEA Manage Install',
        )
        self.assertEqual(
            jumpers_exist['work_type'],
            Job.WorkType.MANAGED_INSTALL,
        )
        self.assertEqual(jumpers_exist['rate'], '22.50')
        self.assertEqual(
            parse_work_type('OGEA repair at PCP')['work_type'],
            Job.WorkType.OGEA_REPAIR,
        )
        self.assertEqual(
            parse_work_type('Copper repair underground')['work_type'],
            Job.WorkType.COPPER_REPAIR,
        )
        # "Copper fault" in a SOGEA description must stay SOGEA
        sogea_copper_fault = parse_work_type(
            'SOGEA repair l Copper fault btwn PCP &premises',
            'SOGEAT2R',
            'SOGEAT2R',
        )
        self.assertEqual(
            sogea_copper_fault['work_type'],
            Job.WorkType.SOGEA_REPAIR,
        )
        self.assertEqual(sogea_copper_fault['rate'], '30.00')
        self.assertEqual(
            parse_work_type('SOGEA self install')['work_type'],
            Job.WorkType.SELF_INSTALL,
        )
        self.assertEqual(
            parse_work_type('SOGEA self install')['rate'],
            '11.50',
        )
        self.assertEqual(
            parse_work_type('FTTCFault is at the customer end', 'FTTCT2R')['work_type'],
            Job.WorkType.OGEA_REPAIR,
        )
        self.assertEqual(
            parse_work_type('FTTC fault at PCP', job_type='FTTCT2R')['work_type'],
            Job.WorkType.OGEA_REPAIR,
        )
        self.assertEqual(
            parse_work_type('FTTCFault is at the customer end', 'FTTCT2R')['rate'],
            '30.00',
        )
        broadband = parse_work_type(
            'SOGEA repair l Visit assure',
            task_name='BroadBandRepair',
            job_type='BroadBandRepair',
        )
        self.assertEqual(broadband['work_type'], Job.WorkType.BROADBAND_REPAIR)
        self.assertEqual(broadband['work_type_label'], 'Broadband repair')
        self.assertEqual(broadband['rate'], '40.00')
        self.assertEqual(
            parse_work_type(
                'SOGEA repair l Fault at customer end',
                task_name='SOGEAT2R',
                job_type='SOGEAT2R',
            )['work_type'],
            Job.WorkType.SOGEA_REPAIR,
        )
        moprd = parse_work_type(
            'Overhead damage report task | Proceedwith caution',
            task_name='MOPRD',
            job_type='MOPRD',
        )
        self.assertEqual(moprd['work_type'], Job.WorkType.MOPRD)
        self.assertEqual(moprd['work_type_label'], 'MOPRD')
        self.assertEqual(moprd['rate'], '25.00')
        self.assertEqual(
            parse_work_type('', task_name='MORPD')['work_type'],
            Job.WorkType.MOPRD,
        )
        # Description alone (no MOPRD token) must not classify as MOPRD
        self.assertEqual(
            parse_work_type('Overhead damage report task')['work_type'],
            '',
        )

    def test_revisit_note(self):
        from datetime import date

        note = format_revisit_note(
            [
                {
                    'date': date(2026, 9, 10),
                    'status_label': 'Complete',
                    'reference': 'MY123',
                }
            ],
            today=date(2026, 9, 16),
        )
        self.assertIn('6 days ago', note)
        self.assertIn('Complete', note)
        self.assertIn('MY123', note)
        self.assertEqual(format_revisit_note([]), '')


SAMPLE_PAYSLIP = """
30/10/2026
YO-MY6021791
BBR-COM Broadband Repair Com
£ 40.00
13/11/2026
30/10/2026
YO-MY6024582
SOGEAT2R Faults
£ 30.00
13/11/2026
29/10/2026
YO-MY6021104
Copper repair
£ 30.00
13/11/2026
29/10/2026
B6-50447855A
SOGEA MI + Copper provisions
£ 42.00
13/11/2026
28/10/2026
YO-MY6010595
Copper repair
£ 30.00
13/11/2026
28/10/2026
YO-MY6006170
BBR-COM Broadband Repair Com
£ 40.00
13/11/2026
28/10/2026
B6-50424184A
SOGEA MI + Copper provisions
£ 42.00
13/11/2026
27/10/2026
B6-50420968A
SOGEA MI + Copper provisions
£ 42.00
13/11/2026
27/10/2026
B6-29419644A
SOGEA MI
£ 22.50
13/11/2026
27/10/2026
NC-NE6007410
BBR-COM Broadband Repair Com
£ 40.00
13/11/2026
26/10/2026
YO-MY5995873
SOGEAT2R Faults
£ 30.00
13/11/2026
26/10/2026
YO-MY5997076
SOGEAT2R Faults
£ 30.00
13/11/2026
23/10/2026
YO-MY5978204
BBR-COM Broadband Repair Com
£ 40.00
13/11/2026
23/10/2026
B6-29540728A
SOGEA MI
£ 22.50
13/11/2026
21/10/2026
YO-MY5969151
BBR-COM Broadband Repair Com
£ 40.00
13/11/2026
20/10/2026
B6-29439157A
SOGEA SI
£ 11.50
13/11/2026
19/10/2026
YO-MY5962277
SOGEAT2R Faults
£ 30.00
13/11/2026
19/10/2026
B6-29237834A
SOGEA SI
£ 11.50
13/11/2026
19/10/2026
B6-29445851A
SOGEA SI
£ 11.50
13/11/2026
19/10/2026
B6-29364664A
SOGEA MI
£ 22.50
13/11/2026
19/10/2026
YO-MY5936404
BBR-COM Broadband Repair Com
£ 40.00
13/11/2026
30/09/2026
20006
Incomplete Work
£ -13.00
13/11/2026
28/09/2026
20006
Incomplete Work
£ -13.00
13/11/2026
"""


def _job(**kwargs):
    defaults = {
        'location': '1 High Street',
        'job_date': date(2026, 10, 30),
        'status': Job.Status.DONE,
        'work_type': Job.WorkType.BROADBAND_REPAIR,
    }
    defaults.update(kwargs)
    return Job(**defaults)


class PayslipTests(SimpleTestCase):
    def test_parses_sample_payslip(self):
        records, errors = parse_payslip(SAMPLE_PAYSLIP)
        self.assertEqual(errors, [])
        self.assertEqual(len(records), 23)
        self.assertEqual(records[0]['reference'], 'YO-MY6021791')
        self.assertEqual(records[0]['amount'], Decimal('40.00'))
        self.assertEqual(records[0]['job_date'], date(2026, 10, 30))
        self.assertEqual(records[0]['paid_date'], date(2026, 11, 13))
        self.assertEqual(records[-1]['reference'], '20006')
        self.assertEqual(records[-1]['amount'], Decimal('-13.00'))
        total = sum((row['amount'] for row in records), Decimal('0.00'))
        self.assertEqual(total, Decimal('622.00'))

    def test_blank_lines_do_not_break_records(self):
        raw = """
        30/10/2026

        YO-MY6021791
        BBR-COM Broadband Repair Com

        £ 40.00
        13/11/2026
        """
        records, errors = parse_payslip(raw)
        self.assertEqual(errors, [])
        self.assertEqual(len(records), 1)

    def test_matches_prefix_and_pay(self):
        jobs = [
            _job(reference='MY6021791', work_type=Job.WorkType.BROADBAND_REPAIR),
            _job(
                reference='50447855A',
                job_date=date(2026, 10, 29),
                work_type=Job.WorkType.MANAGED_INSTALL_JUMPERS,
            ),
        ]
        raw = """
        30/10/2026
        YO-MY6021791
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        29/10/2026
        B6-50447855A
        SOGEA MI + Copper provisions
        £ 42.00
        13/11/2026
        """
        result = reconcile_payslip(raw, jobs)
        self.assertTrue(result['ok'])
        self.assertEqual(result['summary']['matched'], 2)
        self.assertEqual(result['summary']['issue_count'], 0)
        self.assertEqual(result['summary']['payslip_total'], '£82.00')

    def test_full_reference_stored_on_the_job_still_matches(self):
        job = _job(reference='YO-MY6021791')
        raw = """
        30/10/2026
        YO-MY6021791
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        """
        result = reconcile_payslip(raw, [job])
        self.assertEqual(result['summary']['matched'], 1)

    def test_pay_conflict_and_missing_job(self):
        job = _job(
            reference='MY6021791',
            work_type=Job.WorkType.SOGEA_REPAIR,
        )
        raw = """
        30/10/2026
        YO-MY6021791
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        29/10/2026
        YO-MY9999999
        Copper repair
        £ 30.00
        13/11/2026
        """
        result = reconcile_payslip(raw, [job])
        self.assertEqual(len(result['pay_conflicts']), 1)
        self.assertIn('£40.00', result['pay_conflicts'][0]['detail'])
        self.assertIn('£30.00', result['pay_conflicts'][0]['detail'])
        self.assertEqual(result['not_in_planner'][0]['reference'], 'YO-MY9999999')
        self.assertEqual(result['summary']['issue_count'], 2)

    def test_mpu_rate_and_pending_warning(self):
        jobs = [
            _job(
                reference='MY1',
                status=Job.Status.MPU,
                work_type=Job.WorkType.COPPER_REPAIR,
            ),
            _job(
                reference='MY2',
                job_date=date(2026, 10, 29),
                status=Job.Status.PENDING,
                work_type=Job.WorkType.BROADBAND_REPAIR,
            ),
        ]
        raw = """
        30/10/2026
        YO-MY1
        Copper repair
        £ 30.00
        13/11/2026
        29/10/2026
        YO-MY2
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        """
        result = reconcile_payslip(raw, jobs)
        self.assertEqual(len(result['pay_conflicts']), 1)
        self.assertIn('MPU', result['pay_conflicts'][0]['detail'])
        self.assertIn('£15.00', result['pay_conflicts'][0]['detail'])
        self.assertEqual(len(result['warnings']), 1)
        self.assertIn('pending', result['warnings'][0]['detail'])

    def test_date_mismatch_is_a_warning_when_pay_matches(self):
        job = _job(reference='MY6021791', job_date=date(2026, 10, 29))
        raw = """
        30/10/2026
        YO-MY6021791
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        """
        result = reconcile_payslip(raw, [job])
        self.assertEqual(result['summary']['matched'], 0)
        self.assertEqual(len(result['warnings']), 1)
        self.assertIn('29/10/2026', result['warnings'][0]['detail'])

    def test_duplicate_line_and_adjustments(self):
        job = _job(reference='MY6021791')
        raw = """
        30/10/2026
        YO-MY6021791
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        30/10/2026
        YO-MY6021791
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        30/09/2026
        20006
        Incomplete Work
        £ -13.00
        13/11/2026
        """
        result = reconcile_payslip(raw, [job])
        self.assertEqual(result['summary']['matched'], 1)
        self.assertEqual(len(result['duplicates']), 1)
        self.assertEqual(len(result['adjustments']), 1)
        self.assertEqual(result['not_in_planner'], [])
        self.assertEqual(result['summary']['payslip_total'], '£67.00')

    def test_missing_completed_job_inside_the_pay_window(self):
        jobs = [
            _job(reference='MY6021791'),
            _job(
                reference='MY-MISSING',
                job_date=date(2026, 10, 21),
                work_type=Job.WorkType.SELF_INSTALL,
            ),
            _job(
                reference='MY-TOO-EARLY',
                job_date=date(2026, 10, 1),
                work_type=Job.WorkType.SELF_INSTALL,
            ),
            _job(
                reference='MY-PENDING',
                job_date=date(2026, 10, 21),
                status=Job.Status.PENDING,
            ),
            _job(
                reference='MY-FAILED',
                job_date=date(2026, 10, 21),
                status=Job.Status.FAILED,
            ),
        ]
        raw = """
        30/10/2026
        YO-MY6021791
        BBR-COM Broadband Repair Com
        £ 40.00
        13/11/2026
        19/10/2026
        YO-MY5962277
        SOGEAT2R Faults
        £ 30.00
        13/11/2026
        30/09/2026
        20006
        Incomplete Work
        £ -13.00
        13/11/2026
        """
        result = reconcile_payslip(raw, jobs)
        missing_refs = [row['reference'] for row in result['missing_from_payslip']]
        self.assertEqual(missing_refs, ['MY-MISSING'])
        self.assertEqual(result['summary']['window_from'], '19/10/2026')
        self.assertEqual(result['summary']['window_to'], '30/10/2026')
        self.assertEqual(len(result['not_in_planner']), 1)
        self.assertEqual(result['not_in_planner'][0]['reference'], 'YO-MY5962277')
        self.assertEqual(len(result['adjustments']), 1)

    def test_sample_with_no_jobs_flags_payments_and_keeps_deductions(self):
        result = reconcile_payslip(SAMPLE_PAYSLIP, [])
        self.assertEqual(result['summary']['parsed'], 23)
        self.assertEqual(result['summary']['not_in_planner'], 21)
        self.assertEqual(result['summary']['adjustments'], 2)
        self.assertEqual(result['summary']['payslip_total'], '£622.00')
        self.assertEqual(result['summary']['window_from'], '19/10/2026')
        self.assertEqual(result['summary']['window_to'], '30/10/2026')
        self.assertEqual(result['missing_from_payslip'], [])

    def test_empty_paste(self):
        result = reconcile_payslip('   \n', [])
        self.assertFalse(result['ok'])
        self.assertIn('No payment lines', result['error'])


class ObasParseTests(SimpleTestCase):
    def test_one_name_per_line_with_optional_note(self):
        rows, errors = parse_exchange_lines(
            """
            Halifax
            Bradford | north
            # skip me

            Huddersfield\twest
            halifax
            """
        )
        self.assertEqual(errors, [])
        self.assertEqual(
            rows,
            [
                {'name': 'Halifax', 'notes': ''},
                {'name': 'Bradford', 'notes': 'north'},
                {'name': 'Huddersfield', 'notes': 'west'},
            ],
        )

    def test_blank_paste(self):
        rows, errors = parse_exchange_lines('  \n# comment\n')
        self.assertEqual(rows, [])
        self.assertEqual(errors, [])


class YorkshireExchangeTests(SimpleTestCase):
    def test_yorkshire_list_includes_known_exchanges(self):
        rows = yorkshire_exchanges()
        by_name = {row['name']: row for row in rows}
        self.assertGreater(len(rows), 250)
        self.assertEqual(len(by_name), len(rows))
        self.assertEqual(by_name['Halifax']['code'], 'MYHAL')
        self.assertEqual(by_name['Halifax']['std'], '01422')
        self.assertEqual(by_name['Hebden Bridge']['area'], 'Halifax')
        self.assertEqual(by_name['Richmond']['area'], 'Richmond')
        self.assertEqual(by_name['Richmond']['std'], '01748')

    def test_filter_needs_an_area_or_search(self):
        self.assertEqual(filter_yorkshire_exchanges(), [])
        halifax = filter_yorkshire_exchanges('Halifax')
        self.assertTrue(any(row['name'] == 'Hebden Bridge' for row in halifax))
        self.assertTrue(all(row['area'] == 'Halifax' for row in halifax))
        found = filter_yorkshire_exchanges('', 'myhal')
        self.assertEqual([row['name'] for row in found], ['Halifax'])


class PhoneParseTests(SimpleTestCase):
    def test_uk_forms_match_and_format(self):
        self.assertEqual(canonical_tel('07700 900123'), '+447700900123')
        self.assertEqual(canonical_tel('+44 7700 900123'), '+447700900123')
        self.assertEqual(canonical_tel('00447700900123'), '+447700900123')
        self.assertEqual(format_phone_display('+447700900123'), '07700 900 123')
        self.assertEqual(canonical_tel('01422 347890'), '+441422347890')
        self.assertEqual(format_phone_display('+441422347890'), '01422 347890')
        self.assertEqual(format_phone_display('+442079460958'), '020 7946 0958')
        self.assertEqual(canonical_tel('0800 800 154'), '+44800800154')
        self.assertEqual(format_phone_display('+44800800154'), '0800 800 154')
        self.assertEqual(canonical_tel('150'), '150')

    def test_rejects_words_and_blank(self):
        self.assertIsNone(canonical_tel(''))
        self.assertIsNone(canonical_tel('control room'))
        self.assertIsNone(canonical_tel('12'))

    def test_paste_lines(self):
        rows, errors = parse_phone_lines(
            """
            Control | 0800 800 154
            # skip
            Stores | 0330 123 4567 | van kit
            Halifax	01422 347890
            Control | +44 800 800 154
            not a number
            """
        )
        self.assertEqual(errors, ['Line 7 needs a label and a number, separated by |.'])
        self.assertEqual(
            [row['label'] for row in rows],
            ['Control', 'Stores', 'Halifax'],
        )
        self.assertEqual(rows[0]['tel'], '+44800800154')
        self.assertEqual(rows[1]['notes'], 'van kit')
        self.assertEqual(rows[1]['number'], '0330 123 4567')
        self.assertEqual(rows[2]['number'], '01422 347890')


class ContactDirectoryTests(SimpleTestCase):
    def _cards(self, find=''):
        from types import SimpleNamespace
        contacts = [SimpleNamespace(**row) for row in seed_contact_dicts()]
        return contact_groups(contacts, find)

    def test_shared_numbers_keep_one_main_name(self):
        rows = contact_rows()
        by_tel = {}
        for row in rows:
            for number in row['numbers']:
                by_tel.setdefault(number['tel'], []).append(row['name'])
        self.assertEqual(by_tel['+448006781111'], ['DCOE'])
        dcoe = next(row for row in rows if row['name'] == 'DCOE')
        uses = ' '.join(dcoe['uses'])
        self.assertIn('SOGEA', uses)
        self.assertIn('Coach on Demand', uses)
        self.assertIn('Fluidity provision', uses)
        self.assertIn('option 4', uses)
        self.assertEqual(by_tel['+448452238333'], ['Fujitsu (AKA Post Office)'])
        self.assertEqual(by_tel['+448000329941'], ['TAMS / TIES'])
        self.assertEqual(by_tel['+448001695098'], ['A1024 Safety Helpdesk'])
        self.assertGreater(len(rows), 60)
        stored = next(row for row in seed_contact_dicts() if row['name'] == 'DCOE')
        self.assertEqual(stored['number'], '08006781111')
        self.assertEqual(stored['group'], 'openreach')

    def test_search_finds_a_use_on_the_main_card(self):
        names = [row['name'] for group in self._cards('sogea') for row in group['rows']]
        self.assertEqual(names, ['DCOE'])
        sky = [row['name'] for group in self._cards('sky') for row in group['rows']]
        self.assertEqual(sky, ['SKY', 'SKY Business'])

    def test_a_new_group_uses_its_own_name(self):
        from types import SimpleNamespace
        group = SimpleNamespace(pk=9, name='Kelly Internal Numbers')
        contact = SimpleNamespace(
            name='Office',
            number='0800111222',
            extra_numbers='',
            email='',
            notes='',
            group=group,
        )
        groups = contact_groups([contact])
        self.assertEqual([item['title'] for item in groups], ['Kelly Internal Numbers'])
        self.assertEqual(groups[0]['rows'][0]['name'], 'Office')


class LineTestEditTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('linetest-admin', 'a@example.com', 'pass-word-1')
        self.engineer = User.objects.create_user('linetest-eng', 'e@example.com', 'pass-word-1')

    def test_engineer_cannot_change_a_box(self):
        from planner.models import LineTestCard
        self.client.force_login(self.engineer)
        response = self.client.post('/line-tests/dc-voltage/save/', {
            'title': 'Changed',
            'button': 'Changed',
            'summary': 'Nope',
            'fact_id': [''],
            'fact_label': ['Fault'],
            'fact_body': ['Nope'],
        })
        self.assertEqual(response.status_code, 403)
        self.assertEqual(LineTestCard.objects.get(slug='dc-voltage').title, 'DC voltage')
        page = self.client.get('/line-tests/')
        self.assertNotContains(page, 'class="test-edit-form"')
        self.assertNotContains(page, '>Edit</button>')
        self.assertContains(page, 'Copper repair')

    def test_admin_can_rewrite_a_box(self):
        from planner.models import LineTestCard
        self.client.force_login(self.admin)
        card = LineTestCard.objects.get(slug='sogea-repair')
        first = card.facts.order_by('sort_order').first()
        response = self.client.post(f'/line-tests/{card.slug}/save/', {
            'title': 'SOGEA repair',
            'button': 'SOGEA',
            'summary': 'Data only.',
            'fact_id': [str(first.pk), ''],
            'fact_label': ['What it is', 'Extra'],
            'fact_body': ['Still a data line.', 'New line'],
        })
        self.assertRedirects(response, '/line-tests/sogea-repair/', fetch_redirect_response=False)
        card.refresh_from_db()
        self.assertEqual(card.button_label, 'SOGEA')
        self.assertEqual(card.summary, 'Data only.')
        rows = list(card.facts.order_by('sort_order').values_list('label', 'body'))
        self.assertEqual(rows, [('What it is', 'Still a data line.'), ('Extra', 'New line')])
        page = self.client.get('/line-tests/sogea-repair/')
        self.assertContains(page, 'test-edit-form')
        self.assertContains(page, 'Still a data line.')


class LineTestLayoutTests(SimpleTestCase):
    def test_four_job_types_and_copper_skips_gea(self):
        from types import SimpleNamespace
        from planner.line_help import (
            LINE_TEST_JOBS,
            line_test_home,
            line_test_jobs,
            line_test_menu,
            line_test_parent,
            line_test_return_path,
        )

        slugs = ['install']
        for spec in LINE_TEST_JOBS:
            slugs.append(spec['slug'])
            slugs.extend(spec['guides'])
            slugs.extend(spec['faults'])
        cards = [SimpleNamespace(slug=slug) for slug in dict.fromkeys(slugs)]
        jobs = {job['slug']: job for job in line_test_jobs(cards)}
        self.assertEqual(
            [item['slug'] for item in line_test_home(cards)],
            ['copper-repair', 'fttc-repair', 'sogea-repair', 'install'],
        )
        self.assertEqual(
            [card.slug for card in line_test_menu(cards, 'install')['children']],
            ['managed-install', 'sogea-sim'],
        )
        self.assertNotIn('install', jobs)
        copper_guides = [card.slug for card in jobs['copper-repair']['guides']]
        self.assertNotIn('gea', copper_guides)
        self.assertNotIn('dsl-closeout', copper_guides)
        self.assertIn('dc-voltage', [card.slug for card in jobs['copper-repair']['faults']])
        self.assertIn('gea', [card.slug for card in jobs['sogea-repair']['guides']])
        self.assertEqual(line_test_parent('sogea-hr'), 'sogea-repair')
        self.assertEqual(line_test_parent('sogea-bridge-tap'), 'sogea-repair')
        self.assertEqual(line_test_parent('copper-new-e-side'), 'copper-repair')
        self.assertEqual(line_test_parent('copper-spare-pair-dp'), 'copper-repair')
        from planner.line_help import detail_parents, LINE_TEST_DETAILS

        copper_e = next(spec for spec in LINE_TEST_DETAILS if spec['slug'] == 'copper-new-e-side')
        fibre_e = next(spec for spec in LINE_TEST_DETAILS if spec['slug'] == 'fibre-new-e-side')
        spare = next(spec for spec in LINE_TEST_DETAILS if spec['slug'] == 'copper-spare-pair-dp')
        self.assertEqual(detail_parents(copper_e), ('copper-repair', 'fttc-repair'))
        self.assertEqual(
            detail_parents(fibre_e),
            ('sogea-repair', 'managed-install', 'sogea-sim'),
        )
        self.assertEqual(
            detail_parents(spare),
            (
                'copper-repair',
                'fttc-repair',
                'sogea-repair',
                'managed-install',
                'sogea-sim',
            ),
        )
        self.assertEqual(line_test_parent('fibre-new-e-side'), 'sogea-repair')
        self.assertEqual(line_test_return_path('fttc-repair', 'dc-voltage'), '/line-tests/fttc-repair/#dc-voltage')
        self.assertEqual(line_test_return_path('', 'copper-repair'), '/line-tests/copper-repair/')
        self.assertEqual(line_test_return_path('sogea-hr', 'sogea-hr'), '/line-tests/sogea-hr/')
        self.assertEqual(
            line_test_return_path('copper-new-e-side', 'copper-new-e-side'),
            '/line-tests/copper-new-e-side/',
        )


class CopperFlowFormatTests(SimpleTestCase):
    def test_blank_lines_become_numbered_steps(self):
        html = str(format_flow_html(
            'Run a TDR from the NTE.\n\n'
            'If it shows the PCP, go there.\n'
            '- Apply a CPI tone.\n'
            '- Use the wand.\n\n'
            'Call your manager if you cannot do the E side.'
        ))
        self.assertIn('<ol class="test-steps">', html)
        self.assertEqual(html.count('<li>'), 5)
        self.assertIn('<ul class="test-points">', html)
        self.assertIn('Apply a CPI tone.', html)

    def test_a_bullet_list_stays_a_list(self):
        html = str(format_flow_html('- A clear dial tone.\n- A clean PQT to RUE.'))
        self.assertIn('<ul class="test-points">', html)
        self.assertNotIn('<ol', html)

    def test_a_fault_name_on_its_own_line_links_to_its_page(self):
        html = str(format_flow_html(
            '- HR\n- Bridge Tap\n\nplease click on the relevant fault to show more details.',
            {'hr': '/line-tests/sogea-hr/', 'bridge tap': '/line-tests/sogea-bridge-tap/'},
        ))
        self.assertIn('<a class="test-fault-link" href="/line-tests/sogea-hr/">HR</a>', html)
        self.assertIn('<a class="test-fault-link" href="/line-tests/sogea-bridge-tap/">Bridge Tap</a>', html)
        self.assertIn('please click on the relevant fault to show more details.', html)
        self.assertNotIn('please click on the relevant fault to show more details.</a>', html)

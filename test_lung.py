"""Fysische controles van het passieve ééncompartimentmodel."""
import math
import unittest
from lung import simulate, DEFAULT_LUNG
from simulator import Simulator


class LungTests(unittest.TestCase):
    def setUp(self):
        self.values = dict(sPEEP=5, sPIP=20, sRRaw=40, sInsTi=.4, sFIO_2=30)

    def run_model(self, **params):
        return simulate(self.values, dict(DEFAULT_LUNG, **params), "CMV", "PC")

    def test_rc_solution_and_conservation(self):
        _, measured, wave = self.run_model()
        tau = 1 / 1000 * 200
        expected = 15 * (1 - math.exp(-.4 / tau)) * (1 - math.exp(-1.1 / tau)) / (1 - math.exp(-1.5 / tau))
        self.assertAlmostEqual(measured['TVex'], expected)
        self.assertAlmostEqual(measured['MVexp'], expected * 40 / 1000)
        self.assertAlmostEqual(measured['Pmean'], 9)
        samples = wave['samples']
        dt = wave['period'] / (len(samples) - 1)
        integral = sum((a[1] + b[1]) / 2 * dt / 60 * 1000 for a, b in zip(samples, samples[1:]))
        self.assertAlmostEqual(integral, 0, delta=.5)
        self.assertAlmostEqual(samples[0][2], samples[-1][2])

    def test_resistance_and_leak_reduce_expired_volume(self):
        baseline = self.run_model()[1]
        self.assertLess(self.run_model(resistance=1000)[1]['TVex'], baseline['TVex'])
        self.assertLess(self.run_model(leak=.02)[1]['TVex'], baseline['TVex'])
        self.assertEqual(self.run_model(leak=.02)[1]['PIP'], baseline['PIP'])

    def test_cpap_and_unsupported_modes(self):
        for vent, mode in [('PC', 'CPAP'), ('PC', 'HFO'), ('VC', 'CMV')]:
            _, measured, wave = simulate(self.values, DEFAULT_LUNG, mode, vent)
            if mode == 'CPAP':
                self.assertEqual(measured['TVex'], 0)
                self.assertTrue(all(sample == [5, 0, 0] for sample in wave['samples']))
            else:
                self.assertIsNone(measured['TVex'])
                self.assertEqual(wave['samples'], [])

    def test_neonatal_preset_and_volume_limit(self):
        params, measured, wave = self.run_model()
        self.assertEqual(params, dict(compliance=1, resistance=200, leak=0))
        self.assertIn("EasyLung Neonatal", wave['note'])
        self.assertAlmostEqual(measured['TVex'], 12.923, delta=.01)
        self.values.update(sPIP=90, sInsTi=1)
        with self.assertRaisesRegex(ValueError, "50 ml"):
            self.run_model()

    def test_spo2_and_invalid_configuration_are_preserved(self):
        sim = Simulator()
        data = dict(profile=1, values=dict(sim.values, SpO_2=88), status=sim.status.copy())
        sim.configure(data)
        self.assertEqual(sim.values['SpO_2'], 88)
        before = sim.values.copy()
        data['values']['sInsTi'] = 2
        with self.assertRaises(ValueError):
            sim.configure(data)
        self.assertEqual(sim.values, before)
        for params in [dict(compliance=0), dict(resistance=float('nan')), dict(leak=-1)]:
            with self.assertRaises(ValueError):
                self.run_model(**params)


if __name__ == '__main__':
    unittest.main()

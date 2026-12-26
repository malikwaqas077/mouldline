import { PageHead, Section } from '../components/ui'

const REAL = [
  ['Robot reach, joint speed and torque', 'UR10e model from MuJoCo Menagerie, limits from the UR10e data sheet', 'Run the same path on a real arm, first with no paint'],
  ['Spray shape', 'Round fan with a beta profile. The settings are typical, not measured', 'Spray one test plate at three speeds and measure the film'],
  ['Paint that sticks', 'Set at 70% of what hits the surface', 'Weigh parts before and after painting'],
  ['Camera pictures', 'Simulated heights with 1 mm noise, missing points and a tilted belt', 'Record 200 real parts, good and bad'],
  ['Control program', 'Checked against the MATIEC compiler and eight rules', 'Load it on the chosen PLC and repeat with real signals'],
  ['Cooling', 'One-dimensional heat flow with handbook values for PVC. Recycled mixes differ', 'Put a thermocouple in one part'],
  ['Line times', 'My own guesses', 'A stopwatch for one shift'],
  ['Part shapes', 'My own drawings of typical traffic products', 'The real drawings'],
]
const SAFE = [
  ['Risk assessment first', 'ISO 12100 for the machine, then ISO 10218-1 and -2 (2025) for the robot and its cell. A UR10e with a spray gun is not automatically safe to stand beside.'],
  ['Paint and air', 'Solvent paint can make the booth an explosive area under DSEAR, and then a standard UR10e and gun may not be allowed inside. Water-based paint avoids much of this. It should be the first question.'],
  ['Stopping', 'The emergency stop and guard doors belong in a safety controller with a set performance level (ISO 13849-1), separate from the program shown here.'],
  ['Breathing', 'Extraction needs airflow monitoring and regular testing under COSHH. The program here stops painting when airflow is lost.'],
  ['Marking', 'A finished cell is a machine. Someone must sign its UKCA or CE declaration, and that includes a cell built in-house.'],
  ['People', 'The operators know why parts go wrong. They should help set the reject limits and try the cell before it runs alone.'],
]
const ORDER = [
  ['Weeks 1 to 4', 'Watch and time every step. Weigh the paint. Count rejects. Agree which one number matters most.'],
  ['Weeks 5 to 10', 'Test plates and one product. Measure the film and fit the spray model. Try one speed per pass first, because it gives most of the saving and anyone can teach it.'],
  ['Weeks 11 to 20', 'Camera over the belt, recording only. Compare its verdicts with the operators before it rejects anything.'],
  ['After that', 'Join painting, camera and control for one product, then add products by drawing. Stacking needs its own, stronger robot for parts above about 10 kg.'],
]
const Rows = ({ rows }: { rows: string[][] }) => <dl className="space-y-3">{rows.map(([a, b]) => <div key={a}><dt className="font-medium text-sm">{a}</dt><dd className="text-sm text-ink-soft">{b}</dd></div>)}</dl>

export function LimitsPage() {
  return (
    <>
      <PageHead title="What is real here, and what a real cell needs">Nothing on this site has touched a real robot or a real part. This page says which figures can be trusted and what would have to be measured or proved first.</PageHead>
      <Section title="Where the numbers come from">
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Sources of the numbers"><table className="w-full min-w-[640px]">
          <thead><tr className="border-b border-line"><th className="th" scope="col">Part of the demo</th><th className="th" scope="col">What it rests on now</th><th className="th" scope="col">How to make it real</th></tr></thead>
          <tbody>{REAL.map(([a, b, c]) => <tr key={a} className="border-b border-line/60"><th scope="row" className="td text-left font-medium">{a}</th><td className="td">{b}</td><td className="td">{c}</td></tr>)}</tbody></table></div>
      </Section>
      <div className="grid gap-5 md:grid-cols-2 mt-5">
        <Section title="Safety questions before any hardware" note="A starting list, not legal advice."><Rows rows={SAFE} /></Section>
        <div className="space-y-5">
          <Section title="How I would start on a real site"><Rows rows={ORDER} /></Section>
          <Section title="Known limits"><ul className="list-disc pl-5 text-sm space-y-1.5">
            <li>Paint hits only surfaces that face the gun. Shadows cast by one part of a shape on another are not worked out, so deep ribs and holes would look better here than in life.</li>
            <li>Runs, drying and paint bouncing off are not modelled.</li><li>The gun opens and closes at once. A real valve takes some hundredths of a second.</li>
            <li>Contact is checked against simple shapes around the arm and a box around the part, without the hoses.</li><li>One part is in the cell at a time. Overlapping the steps would raise output.</li>
            <li>The word “stem” is taken to mean the plastic left where the mould was filled. The camera finds it and the program plans the cut, but the cutting force is not modelled.</li></ul></Section>
        </div>
      </div>
    </>
  )
}

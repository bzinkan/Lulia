// Lulia search labels for two read-only PDFs, independent of the wording used for alignment.
// C3 rows contain the PDF page followed by one label per band. A null has no code in that band.
const bands = ['K-2', '3-5', '6-8', '9-12'];
const c3 = {
  'D1.1': [24, 'Why my question matters', 'Why a question matters to others', 'Questions and big ideas', 'Questions about enduring issues'],
  'D1.2': [24, 'Ideas behind a big question', 'Interpreting big questions', 'Expert agreement on big questions', 'Debates behind big questions'],
  'D1.3': [25, 'Facts behind supporting questions', 'Interpreting supporting questions', 'Expert agreement on supporting questions', 'Debates behind supporting questions'],
  'D1.4': [25, 'Connecting questions', 'Building an inquiry', 'How questions reinforce each other', 'New questions from sources'],
  'D1.5': [25, 'Choosing useful sources', 'Sources with different opinions', 'Sources and points of view', 'Comparing sources and their uses'],
  'D2.CIV.1': [32, 'Who has authority?', 'Powers of government officials', 'Citizens, parties, groups and media', 'Political institutions and their powers'],
  'D2.CIV.2': [32, 'Roles in the community', 'Participation in democracy', 'Voting, juries and other civic roles', 'Citizenship and models of democracy'],
  'D2.CIV.3': [32, 'Why we have rules', 'Laws and the Constitution', 'Origins of laws and treaties', 'How laws and treaties maintain order'],
  'D2.CIV.4': [32, null, 'Rules and freedoms', 'Branches of government and limits on power', 'Changing constitutional powers'],
  'D2.CIV.5': [32, 'What governments do', 'How governments are organized', 'Government systems and constitutions', 'Responses to social and political problems'],
  'D2.CIV.6': [32, 'Working together in a community', 'Benefits and challenges of teamwork', 'How organizations shape daily life', 'Government, civil society and markets'],
  'D2.CIV.7': [33, 'Civic virtues at school', 'Democracy at school', 'Civic participation in the community', 'Civic virtues in group work'],
  'D2.CIV.8': [33, 'Fairness and equality', 'Democratic principles', 'US founding documents', 'Democracy across political systems'],
  'D2.CIV.9': [33, 'Discussion rules and listening', 'Making group decisions', 'Comparing group deliberation', 'Deliberation in different settings'],
  'D2.CIV.10': [33, 'Comparing points of view', 'Values behind civic opinions', 'Personal interests and public issues', 'Personal interests and human rights'],
  'D2.CIV.11': [34, 'Classroom decisions', 'Comparing decision procedures', 'Public purpose and decision rules', 'Evaluating government decision processes'],
  'D2.CIV.12': [34, 'School and classroom rules', 'Changing rules and laws', 'Laws and public problems', 'Challenging laws'],
  'D2.CIV.13': [34, null, 'How public policies develop', 'Policy implementation and effects', 'Unintended policy outcomes'],
  'D2.CIV.14': [34, 'Improving our community', 'Social change over time', 'Social change and the common good', 'Social change and rights'],
  'D2.ECO.1': [36, 'Scarcity and choices', 'Costs and benefits', 'Economic decisions and well-being', 'Policy incentives and trade-offs'],
  'D2.ECO.2': [36, 'Personal costs and benefits', 'Positive and negative incentives', 'Comparing economic solutions', 'Marginal costs and benefits'],
  'D2.ECO.3': [37, 'Skills for making goods and services', 'Resources for production', 'Buyers, sellers and markets', 'Production and distribution incentives'],
  'D2.ECO.4': [37, 'Local goods and services', 'Specialization and trade', 'Competition, prices and wages', 'Measuring market competition'],
  'D2.ECO.5': [37, 'Local prices', 'Money and exchange', 'Money and transaction costs', 'Effects of competition'],
  'D2.ECO.6': [37, 'Earning income', 'Skills, productivity and earnings', 'Supply and demand', 'Market failures and government'],
  'D2.ECO.7': [37, 'Production costs', 'Profits and sellers', 'Innovation and entrepreneurship', 'Evaluating market policies'],
  'D2.ECO.8': [37, null, 'External costs and benefits', 'Externalities in markets', 'Unintended market policy effects'],
  'D2.ECO.9': [37, 'What banks do', 'Financial institutions', 'Corporations, nonprofits and unions', 'Property rights and markets'],
  'D2.ECO.10': [38, 'Saving money', 'Interest rates', 'Interest, borrowing and investment', 'Spending, production and money supply'],
  'D2.ECO.11': [38, null, 'Inflation, deflation and unemployment', 'Jobs, inflation and growth data', 'Economic indicators and forecasts'],
  'D2.ECO.12': [38, 'Government goods and services', 'Funding public services', 'Effects of inflation and unemployment', 'Monetary and fiscal policy'],
  'D2.ECO.13': [38, 'Capital goods and skills', 'Capital and productivity', 'Productivity and living standards', 'Technology, capital and growth'],
  'D2.ECO.14': [39, 'Why countries trade', 'Trade and interdependence', 'Trade barriers', 'Comparative advantage in trade'],
  'D2.ECO.15': [39, 'Imports and exports', 'Effects of economic interdependence', 'Trade policy costs and benefits', 'Effects of globalization'],
  'D2.GEO.1': [41, 'Maps of familiar places', 'Making maps of new places', 'Mapping spatial patterns', 'Digital maps and spatial patterns'],
  'D2.GEO.2': [41, 'Maps and photos of places', 'Satellite images and environments', 'Mapping environmental change', 'Maps of political and economic patterns'],
  'D2.GEO.3': [41, 'Maps and globes', 'Map scale', 'Digital maps and graphs', 'Spatial data at different scales'],
  'D2.GEO.4': [42, 'Weather, climate and daily life', 'Culture and adaptation', 'Economic choices and the environment', 'People and physical systems'],
  'D2.GEO.5': [42, 'How people change places', 'How places change over time', 'Comparing cultures and environments', 'Policy choices and changing places'],
  'D2.GEO.6': [42, 'Features of a place', 'Where people live', 'Place, culture and identity', 'Settlement and environmental impact'],
  'D2.GEO.7': [43, 'Movement of people, goods and ideas', 'Movement and distribution', 'Transport, communication and ideas', 'Migration and the spread of ideas'],
  'D2.GEO.8': [43, 'Using resources to meet needs', 'Natural resources and settlement', 'Environment and settlement patterns', 'Urban, suburban and rural patterns'],
  'D2.GEO.9': [43, 'Local environment and work', 'Disasters and migration', 'Environmental change and conflict', 'Climate, migration and land use'],
  'D2.GEO.10': [44, 'How regions change', 'Different regional environments', 'Regional culture and environment', 'Trade and land use patterns'],
  'D2.GEO.11': [44, 'Where products come from', 'Economic connections over time', 'Production and world trade', 'Scarce resources and global conflict'],
  'D2.GEO.12': [44, 'How disasters affect people', 'Disasters across regions', 'Population and land use', 'Disasters, trade and migration'],
  'D2.HIS.1': [46, 'Timelines and event order', 'Timelines of simultaneous events', 'Connecting events in context', 'Events in time and place'],
  'D2.HIS.2': [46, 'Then and now', 'Daily life across periods', 'Change and continuity', 'Patterns across historical eras'],
  'D2.HIS.3': [46, 'People who changed history', 'Who shaped historical changes?', 'Why people mattered in history', 'Historical significance in context'],
  'D2.HIS.4': [47, 'Past and present viewpoints', 'Different views in one era', 'What shaped historical viewpoints?', 'Interacting influences on perspectives'],
  'D2.HIS.5': [47, null, 'Context and viewpoints', 'Changes in viewpoints', 'Historical context and perspectives today'],
  'D2.HIS.6': [47, 'Two accounts of one event', 'Point of view in sources', 'Whose perspective shaped the record?', 'How historians shape accounts'],
  'D2.HIS.7': [47, null, null, null, 'Present views of the past'],
  'D2.HIS.8': [47, null, null, null, 'Missing voices in historical sources'],
  'D2.HIS.9': [48, 'Types of historical sources', 'Using sources to explain events', 'Sources in secondary accounts', 'Evidence and historical interpretations'],
  'D2.HIS.10': [48, 'Learning from historical sources', 'Comparing historical sources', 'Gaps in the historical record', 'Limits of evidence and interpretation'],
  'D2.HIS.11': [48, 'Author, place and date', 'Source purpose and audience', 'Tracing source origins', 'Source context and usefulness'],
  'D2.HIS.12': [48, 'Questions about a source', 'Connecting sources to events', 'Questions for further research', 'Pursuing new sources'],
  'D2.HIS.13': [48, null, 'Choosing useful historical sources', 'Relevance of historical sources', 'Evaluating sources in a secondary account'],
  'D2.HIS.14': [49, 'Why events happened', 'Cause and effect', 'Multiple causes and effects', 'Complex causes and effects'],
  'D2.HIS.15': [49, null, null, 'Weighing causes', 'Long-term causes and triggers'],
  'D2.HIS.16': [49, 'Most likely reasons for an event', 'Evidence for historical claims', 'Building a historical argument', 'Combining evidence and interpretations'],
  'D2.HIS.17': [49, null, 'Claims in secondary sources', 'Comparing historical arguments', 'Accuracy of historical arguments'],
  'D3.1': [54, 'Gathering information', 'Choosing multiple sources', 'Corroborating sources', 'Gathering diverse viewpoints'],
  'D3.2': [54, 'Fact and opinion', 'Credibility, fact and opinion', 'Credibility and intended use', 'Expert judgment of credibility'],
  'D3.3': [55, null, 'Evidence from multiple sources', 'Limits of evidence', 'Conflicting evidence and revised claims'],
  'D3.4': [55, null, 'Evidence for a claim', 'Claims and counterclaims', 'Refining claims and counterclaims'],
  'D4.1': [60, 'Giving reasons', 'Arguments from evidence', 'Strengths and limits of arguments', 'Counterclaims and gaps in evidence'],
  'D4.2': [60, 'Putting explanations in order', 'Explaining with examples and data', 'Evaluating an explanation', 'Explanations for different purposes'],
  'D4.3': [60, 'Sharing a summary', 'Presenting beyond the classroom', 'Adapting to an outside audience', 'Presenting to varied audiences'],
  'D4.4': [61, 'Asking about arguments', 'Critiquing arguments', 'Credibility of arguments', 'Testing claims and evidence'],
  'D4.5': [61, 'Questions about explanations', 'Critiquing explanations', 'Structure of explanations', 'Evaluating reasoning and details'],
  'D4.6': [62, 'Problems and community solutions', 'Challenges in solving public problems', 'Problems at different scales', 'Interdisciplinary analysis of problems'],
  'D4.7': [62, 'Ways to help', 'Predicting effects of action', 'Capacity for group action', 'Evaluating options for civic action'],
  'D4.8': [62, 'Listening, voting and consensus', 'Democratic decisions at school', 'Democratic action beyond school', 'Strategies for civic decisions'],
};

// NGSS high school expectations are shared across grades 9–12.
const ngss = {
  'HS-ESS1-1': [92, 'Solar energy and nuclear fusion'],
  'HS-ESS1-2': [92, 'Evidence for the Big Bang'],
  'HS-ESS1-3': [92, 'How stars make elements'],
  'HS-ESS1-4': [92, 'Predicting orbital motion'],
  'HS-ESS1-5': [94, 'Plate tectonics and crust age'],
  'HS-ESS1-6': [94, 'Evidence of early Earth'],
  'HS-ESS2-1': [94, 'Continents and ocean floors'],
  'HS-ESS2-2': [96, 'Feedback in Earth systems'],
  'HS-ESS2-3': [96, 'Convection inside Earth'],
  'HS-ESS2-4': [98, 'Energy balance and climate'],
  'HS-ESS2-5': [96, 'Water and surface processes'],
  'HS-ESS2-6': [96, 'Modeling the carbon cycle'],
  'HS-ESS2-7': [96, 'Coevolution of Earth and life'],
  'HS-ESS3-1': [99, 'Resources, hazards and human activity'],
  'HS-ESS3-2': [99, 'Energy and mineral trade-offs'],
  'HS-ESS3-3': [99, 'Simulating resource use and biodiversity'],
  'HS-ESS3-4': [99, 'Technology to reduce environmental harm'],
  'HS-ESS3-5': [98, 'Forecasting climate change'],
  'HS-ESS3-6': [99, 'Human activity and Earth systems'],
  'HS-ETS1-1': [102, 'Design constraints for global challenges'],
  'HS-ETS1-2': [102, 'Breaking down engineering problems'],
  'HS-ETS1-3': [102, 'Comparing design trade-offs'],
  'HS-ETS1-4': [102, 'Simulating design impacts'],
  'HS-LS1-1': [80, 'DNA, proteins and specialized cells'],
  'HS-LS1-2': [80, 'Interacting systems in organisms'],
  'HS-LS1-3': [80, 'Feedback and homeostasis'],
  'HS-LS1-4': [85, 'Mitosis and cell differentiation'],
  'HS-LS1-5': [81, 'Photosynthesis and energy storage'],
  'HS-LS1-6': [81, 'Building molecules from sugars'],
  'HS-LS1-7': [81, 'Energy in cellular respiration'],
  'HS-LS2-1': [83, 'Ecosystems and carrying capacity'],
  'HS-LS2-2': [83, 'Biodiversity and population patterns'],
  'HS-LS2-3': [81, 'Aerobic and anaerobic conditions'],
  'HS-LS2-4': [81, 'Energy flow through ecosystems'],
  'HS-LS2-5': [81, 'Photosynthesis and the carbon cycle'],
  'HS-LS2-6': [83, 'Ecosystem stability and change'],
  'HS-LS2-7': [83, 'Reducing human impacts on biodiversity'],
  'HS-LS2-8': [83, 'Group behavior and survival'],
  'HS-LS3-1': [85, 'DNA, chromosomes and inheritance'],
  'HS-LS3-2': [85, 'Meiosis, mutations and genetic variation'],
  'HS-LS3-3': [85, 'Probability and distribution of traits'],
  'HS-LS4-1': [87, 'Evidence for evolution and common ancestry'],
  'HS-LS4-2': [87, 'Factors driving evolution'],
  'HS-LS4-3': [87, 'Statistics and advantageous traits'],
  'HS-LS4-4': [87, 'Natural selection and adaptation'],
  'HS-LS4-5': [87, 'Environmental change and extinction'],
  'HS-LS4-6': [83, 'Simulating biodiversity protection'],
  'HS-PS1-1': [68, 'Periodic table and electron patterns'],
  'HS-PS1-2': [70, 'Predicting chemical reactions'],
  'HS-PS1-3': [68, 'Electrical forces between particles'],
  'HS-PS1-4': [70, 'Chemical bonds and energy'],
  'HS-PS1-5': [70, 'Temperature, concentration and reaction rates'],
  'HS-PS1-6': [70, 'Chemical equilibrium and yield'],
  'HS-PS1-7': [70, 'Conservation of mass'],
  'HS-PS1-8': [68, 'Fission, fusion and radioactive decay'],
  'HS-PS2-1': [72, 'Newton’s second law and acceleration'],
  'HS-PS2-2': [72, 'Conservation of momentum'],
  'HS-PS2-3': [72, 'Reducing collision forces'],
  'HS-PS2-4': [72, 'Gravity and electrostatic forces'],
  'HS-PS2-5': [72, 'Electric currents and magnetic fields'],
  'HS-PS2-6': [68, 'Molecular structure of designed materials'],
  'HS-PS3-1': [74, 'Energy accounting in systems'],
  'HS-PS3-2': [74, 'Kinetic and potential energy'],
  'HS-PS3-3': [74, 'Energy conversion devices'],
  'HS-PS3-4': [74, 'Thermal energy transfer'],
  'HS-PS3-5': [74, 'Energy in electric and magnetic fields'],
  'HS-PS4-1': [76, 'Wavelength, frequency and wave speed'],
  'HS-PS4-2': [76, 'Digital transmission and storage'],
  'HS-PS4-3': [76, 'Wave and particle models of light'],
  'HS-PS4-4': [76, 'Absorption of electromagnetic radiation'],
  'HS-PS4-5': [76, 'Communication and wave technology'],
};

export const C3_PDF = 'https://www.socialstudies.org/sites/default/files/c3/c3-framework-for-social-studies-rev0617.pdf';
export const NGSS_PDF = 'https://www.nextgenscience.org/sites/default/files/AllTopic.pdf';

// The API sends page numbers only for the pinned PDF digest. Require the matching
// edition, grade band, subject and page too. A future edition keeps the basic guide.
export function referencePreview(review) {
  if (review.status !== 'unavailable') return null;
  const source = review.publication;
  const vt = /^VT\/(K|[1-9]|1[0-2])\/Social Studies$/.exec(review.key);
  const ct = /^CT\/(9|10|11|12)\/Science$/.test(review.key);
  let band;
  if (vt && source.id === 'vt-social-2017' && source.source_url === C3_PDF && source.edition === 'C3 Framework (adopted 2017)') {
    const grade = vt[1] === 'K' ? 0 : Number(vt[1]);
    band = grade <= 2 ? 0 : grade <= 5 ? 1 : grade <= 8 ? 2 : 3;
  } else if (ct && source.id === 'ct-ngss-2015' && source.source_url === NGSS_PDF && source.edition === 'NGSS (adopted 2015)') {
    band = 3;
  } else return null;

  const titles = {};
  const suffix = '.' + bands[band];
  for (const code of source.missing) {
    if (vt && !code.endsWith(suffix)) return null;
    const entry = vt ? c3[code.slice(0, -suffix.length)] : ngss[code];
    const title = entry?.[vt ? band + 1 : 1];
    if (!title || entry[0] !== source.reference_pages[code]) return null;
    titles[code] = title;
  }
  return {
    titles,
    scope: 'Grades ' + bands[band].replace('-', '–'),
    example: ct ? 'photosynthesis' : ['voting', 'trade', 'maps', 'policy'][band],
  };
}

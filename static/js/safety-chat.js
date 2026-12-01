const safetyChat = document.querySelector('[data-safety-chat]');

if (safetyChat) {
  const panel = safetyChat.querySelector('.safety-chat-panel');
  const toggle = safetyChat.querySelector('.safety-chat-toggle');
  const close = safetyChat.querySelector('.safety-chat-close');
  const form = safetyChat.querySelector('form');
  const question = form.querySelector('input');
  const messages = safetyChat.querySelector('.safety-chat-messages');
  const content = safetyChat.querySelector('.safety-chat-content');

  const jobScams = { label: 'FTC guide to job scams', url: 'https://consumer.ftc.gov/articles/job-scams' };
  const saps = { label: 'How to report a crime in South Africa', url: 'https://www.saps.gov.za/services/report_crime.php' };
  const guidance = [
    {
      matches: /\b(?:scammed|already (?:paid|sent|shared)|lost money|money back|recover (?:my )?money|report (?:a |the )?(?:scam|fraud)|(?:sent|shared|gave) (?:my |them )?(?:money|bank details|passport|id|password|otp))\b/i,
      lead: 'If money or account details were involved, contact your bank or payment provider now using its official app or number.',
      steps: [
        'Ask the provider how to secure your account and whether the payment can be stopped or disputed.',
        'Stop contact. Keep screenshots, messages, recruiter profiles and payment receipts as evidence.',
        'If you shared a password, change it on the real service and turn on two-step verification. Change it anywhere else you reused it.',
        'Report the listing to the platform that hosted it. In South Africa, you can report the incident at a police station.',
      ],
      links: [saps, jobScams],
    },
    {
      matches: /\b(?:pay|payment|deposit|fee|fees|cost|charge|charged|upfront|transfer|money)\b/i,
      lead: 'A request to pay to get an interview or secure a job is a serious warning sign.',
      steps: [
        'Pause before sending money for registration, equipment, training or screening.',
        'Find the employer’s official careers page and ask its HR team whether the vacancy and fee request are genuine.',
        'Use a number or email you find independently of the advert.',
      ],
      links: [jobScams],
    },
    {
      matches: /\b(?:fake|recruiter|recruiters|recruitment|legit|legitimate|real|verify|verification|email|whatsapp|telegram|job offer|red flags?|warning signs?|scam|fraud)\b/i,
      lead: 'Verify the vacancy and recruiter directly with the employer.',
      steps: [
        'Look for the vacancy on the company’s official careers page.',
        'Check the sender’s full email domain for misspellings or lookalike addresses. A private email address is a reason to check further.',
        'Contact the employer using details you find independently. Ask whether the recruiter is authorised and whether the vacancy exists.',
        'Be cautious about demands for money, pressure to act immediately and requests for ID or bank details early in the process.',
      ],
      links: [jobScams],
    },
  ];

  function setOpen(isOpen) {
    panel.hidden = !isOpen;
    toggle.setAttribute('aria-expanded', String(isOpen));
    if (isOpen) close.focus();
    else toggle.focus();
  }

  function addMessage(text, fromUser = false) {
    const bubble = document.createElement('div');
    bubble.className = fromUser ? 'safety-message safety-message-user' : 'safety-message';
    const paragraph = document.createElement('p');
    paragraph.textContent = text;
    bubble.append(paragraph);
    messages.append(bubble);
    return bubble;
  }

  function answer(text) {
    const topic = guidance.find(({matches}) => matches.test(text));
    if (!topic) {
      return addMessage('I can help with interview fees, verifying recruiters or what to do after a job scam. Try one of the suggested questions, or use Advert Checker to assess a full advert.');
    }

    const bubble = addMessage(topic.lead);
    const steps = document.createElement('ul');
    topic.steps.forEach((step) => {
      const item = document.createElement('li');
      item.textContent = step;
      steps.append(item);
    });
    bubble.append(steps);

    const sources = document.createElement('p');
    sources.className = 'safety-chat-sources';
    topic.links.forEach(({label, url}) => {
      const link = document.createElement('a');
      link.href = url;
      link.textContent = label;
      sources.append(link);
    });
    bubble.append(sources);
    return bubble;
  }

  function ask(text) {
    const trimmed = text.trim();
    if (!trimmed) {
      question.focus();
      return;
    }
    addMessage(trimmed, true);
    const response = answer(trimmed);
    question.value = '';
    content.scrollTop += response.getBoundingClientRect().top - content.getBoundingClientRect().top - 12;
  }

  toggle.hidden = false;
  toggle.addEventListener('click', () => setOpen(panel.hidden));
  close.addEventListener('click', () => setOpen(false));
  safetyChat.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !panel.hidden) {
      event.preventDefault();
      setOpen(false);
    }
  });
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    ask(question.value);
  });
  safetyChat.querySelectorAll('[data-chat-question]').forEach((button) => {
    button.addEventListener('click', () => ask(button.dataset.chatQuestion));
  });
}

/** Add, change, reorder and archive people. */
import * as api from '../api.js';
import {h, textOn} from '../dom.js';
import {t} from '../i18n.js';
import {avatar} from '../views.js';
import {choice, COLORS, field, form, group, Problem, sortable, submit} from './forms.js';

const PICTURE_SIZE = 256;

export async function render(app, argument) {
  const people = await api.people();
  if (argument === 'new') return editor(app, null, people);
  const person = argument && people.find(item => item.id === Number(argument));
  return person ? editor(app, person, people) : list(app, people);
}

function list(app, people) {
  const active = people.filter(person => !person.archived);
  const archived = people.filter(person => person.archived);
  const content = person => [avatar(person), h('span', {}, h('strong', {}, person.name))];
  return [
    h('h1', {}, t('page_people')),
    h('div', {class: 'actions'}, h('button', {
      class: 'primary', onclick: () => app.go('people/new'),
    }, t('add_person'))),
    h('h2', {}, t('on_the_board')),
    sortable(active, {
      open: person => app.go(`people/${person.id}`), content, name: person => person.name,
      onMove: async moved => {
        await api.orderPeople(moved.map(person => person.id)).catch(() => app.notify(t('error_save')));
        app.go('people');
      },
    }),
    ...archived.length ? [
      h('h2', {}, t('archived')),
      h('ul', {class: 'list'}, ...archived.map(person => h('li', {class: 'item'},
        h('span', {class: 'item-main'}, ...content(person)),
        h('button', {
          class: 'secondary', 'aria-label': t('restore_name', {name: person.name}),
          onclick: async () => {
            await api.restorePerson(person.id).then(() => app.notify(t('restored', {name: person.name})),
              () => app.notify(t('error_save')));
            app.go('people');
          },
        }, t('restore'))))),
    ] : [],
  ];
}

function editor(app, person, people) {
  const used = people.filter(item => !item.archived).map(item => item.color);
  let color = person?.color ?? COLORS.find(item => !used.includes(item)) ?? COLORS[0];
  let {kind, value} = person?.avatar ?? {kind: 'initial', value: ''};
  let image = kind === 'image' ? value : '';

  const name = h('input', {
    value: person?.name ?? '', maxlength: 40, required: true, autocomplete: 'off', oninput: () => draw(),
  });
  const emoji = h('input', {
    value: kind === 'emoji' ? value : '', maxlength: 16, autocomplete: 'off', oninput: () => draw(),
  });
  const file = h('input', {type: 'file', accept: 'image/*', onchange: () => upload()});
  const error = h('p', {class: 'error', role: 'alert'});
  const preview = h('div', {class: 'preview'});
  const emojiField = field(t('emoji'), emoji, t('emoji_hint'));
  const pictureField = field(t('picture'), file, t('picture_hint'));

  const chosen = () => ({kind, value: {initial: '', emoji: emoji.value.trim(), image}[kind]});
  function draw() {
    const item = chosen();
    const ready = item.kind === 'initial' || item.value;
    preview.replaceChildren(avatar({
      name: name.value, color, avatar: ready ? item : {kind: 'initial', value: ''},
    }));
    emojiField.hidden = kind !== 'emoji';
    pictureField.hidden = kind !== 'image';
  }
  async function upload() {
    error.textContent = '';
    if (!file.files[0]) return;
    try {
      ({id: image} = await api.addImage(await toPng(file.files[0])));
    } catch {
      error.textContent = t('error_picture');
    }
    draw();
  }
  draw();

  const colors = [...new Set([...COLORS, color])].map(item => h('button', {
    type: 'button', class: 'swatch', style: {background: item, color: textOn(item)},
    'aria-pressed': String(item === color), 'aria-label': t('color_name', {color: item}),
    onclick: event => {
      color = item;
      for (const button of colors) button.setAttribute('aria-pressed', String(button === event.currentTarget));
      draw();
    },
  }));

  return [
    h('h1', {}, person ? t('edit_person') : t('add_person')),
    preview,
    form(async () => {
      const item = chosen();
      if (item.kind !== 'initial' && !item.value) throw new Problem(t('need_avatar'));
      const body = {name: name.value, color, avatar: item};
      if (person) await api.updatePerson(person.id, body);
      else await api.addPerson(body);
      app.notify(t('saved', {name: name.value}));
      app.go('people');
    },
    field(t('name'), name),
    group(t('color'), h('div', {class: 'chips'}, ...colors)),
    group(t('shown_as'), choice([
      ['initial', t('initial')], ['emoji', t('emoji')], ['image', t('picture')],
    ], kind, next => { kind = next; draw(); })),
    emojiField, pictureField, error,
    person ? null : h('p', {class: 'muted'}, t('new_person_hint')),
    h('div', {class: 'actions'},
      h('button', {type: 'button', class: 'secondary', onclick: () => app.go('people')}, t('cancel')),
      submit(t('save')))),
    person && !person.archived && used.length > 1 ? h('div', {class: 'actions'}, h('button', {
      class: 'secondary danger',
      onclick: async () => {
        try {
          await api.archivePerson(person.id);
          app.notify(t('archived_name', {name: person.name}));
          app.go('people');
        } catch {
          app.notify(t('error_save'));
        }
      },
    }, t('archive_person'))) : null,
    person && !person.archived && used.length > 1
      ? h('p', {class: 'muted'}, t('archive_person_hint')) : null,
  ];
}

/** Crop a picture to a small square. Drawing it again also drops the location and other details. */
async function toPng(file) {
  const picture = await createImageBitmap(file);
  const side = Math.min(picture.width, picture.height);
  const canvas = h('canvas', {width: PICTURE_SIZE, height: PICTURE_SIZE});
  const context = canvas.getContext('2d');
  context.imageSmoothingQuality = 'high';
  context.drawImage(picture, (picture.width - side) / 2, (picture.height - side) / 2, side, side,
    0, 0, PICTURE_SIZE, PICTURE_SIZE);
  return new Promise((resolve, reject) => {
    canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error('no picture')), 'image/png');
  });
}

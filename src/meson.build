conf = configuration_data()
conf.set('PYTHON', python.find_installation('python3').full_path())
conf.set('VERSION', meson.project_version())
conf.set('pkgdatadir', pkgdatadir)

configure_file(
  input: 'docpaid.in',
  output: meson.project_name(),
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

pkg = 'docpaid'

install_data(
  pkg / '__init__.py',
  pkg / 'main.py',
  pkg / 'database.py',
  install_dir: pkgdatadir / pkg,
)

install_data(
  pkg / 'windows/__init__.py',
  pkg / 'windows/main_window.py',
  install_dir: pkgdatadir / pkg / 'windows',
)

install_data(
  pkg / 'views/__init__.py',
  pkg / 'views/dashboard_view.py',
  pkg / 'views/header.py',
  pkg / 'views/person_list_view.py',
  pkg / 'views/rechnung_list_view.py',
  pkg / 'views/rechnung_detail_view.py',
  install_dir: pkgdatadir / pkg / 'views',
)

install_data(
  pkg / 'dialogs/__init__.py',
  pkg / 'dialogs/person_dialog.py',
  pkg / 'dialogs/rechnung_dialog.py',
  pkg / 'dialogs/erstattung_dialog.py',
  install_dir: pkgdatadir / pkg / 'dialogs',
)

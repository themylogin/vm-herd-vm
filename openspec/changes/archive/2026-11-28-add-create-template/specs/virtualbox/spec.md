# Spec Delta

## ADDED Requirements

### Requirement: Template disks
To make the template `<name>` from the machine `<vm>`, the provider SHALL create `<vm.templates>/<name>`. It SHALL copy `<vm.directory>/<vm>/disk<index>.vdi` to `<vm.templates>/<name>/disk<index>.vdi` for index 1, 2 and so on, and stop at the first index with no file. It SHALL run no `VBoxManage` command. It SHALL refuse with an error that names the directory when `<vm.templates>/<name>` exists.

#### Scenario: Two disks
- **GIVEN** `<vm.directory>/build` holds `disk1.vdi`, `disk2.vdi` and `disk4.vdi`
- **WHEN** the provider makes the template `Ubuntu-CLI` from `build`
- **THEN** `<vm.templates>/Ubuntu-CLI` holds copies of `disk1.vdi` and `disk2.vdi`
- **AND** it holds no `disk4.vdi`
- **AND** the provider runs no command

#### Scenario: Directory exists
- **GIVEN** `<vm.templates>/Blank` exists without `template.yaml`
- **WHEN** the provider makes the template `Blank`
- **THEN** it fails with a message that contains `<vm.templates>/Blank`
- **AND** `<vm.templates>/Blank` stays as it was

#### Scenario: Missing templates directory
- **GIVEN** `vm.templates` does not exist
- **WHEN** the provider makes the template `Ubuntu-CLI`
- **THEN** it creates `vm.templates` and `<vm.templates>/Ubuntu-CLI`

### Requirement: Template file
After the last disk copy, the provider SHALL write the `template` value as YAML to `<vm.templates>/<name>/template.yaml`. Parsing that file SHALL give the same value. Until the provider writes that file, `list_templates` SHALL not return `<name>`.

#### Scenario: Written last
- **WHEN** the provider makes the template `Ubuntu-CLI` with `template` `{"cpus": 2, "disks": 6}`
- **THEN** `template.yaml` appears after the disk copies
- **AND** `list_templates` returns `{"name": "Ubuntu-CLI", "template": {"cpus": 2, "disks": 6}}`

### Requirement: Template cleanup
When a step of the template creation fails after the provider created `<vm.templates>/<name>`, the provider SHALL remove that directory and then fail with the error of the step.

#### Scenario: Copy fails
- **GIVEN** the copy of `disk2.vdi` fails
- **WHEN** the provider makes the template `Ubuntu-CLI` from `build`
- **THEN** it fails with the error of the copy
- **AND** `<vm.templates>/Ubuntu-CLI` does not exist

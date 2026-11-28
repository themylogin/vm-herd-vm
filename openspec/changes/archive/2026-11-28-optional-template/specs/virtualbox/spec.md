# Spec Delta

## MODIFIED Requirements

### Requirement: Template disk copy
When `<vm.templates>/<template>/disk<index>.vdi` exists, the provider SHALL, after `createmedium` and before `storageattach`, run `closemedium disk <vdi>`, copy the template file over `<vdi>`, and run `internalcommands sethduuid <vdi>`. The fresh UUID keeps two machines from one template apart. With `template` `null`, the provider SHALL read no file in `vm.templates`, and every disk SHALL stay blank.

#### Scenario: Template with one disk
- **GIVEN** `Ubuntu-CLI` holds `disk1.vdi` only
- **WHEN** the provider creates `build` from `Ubuntu-CLI` with `disks` 2
- **THEN** `disk1.vdi` of `build` is a copy of the template file with a new UUID
- **AND** `disk2.vdi` of `build` is a blank disk

#### Scenario: No template
- **WHEN** the provider creates `build` with `template` `null` and `disks` 3
- **THEN** it runs `createmedium` and `storageattach` for `disk1.vdi`, `disk2.vdi` and `disk3.vdi`
- **AND** it runs no `closemedium disk` and no `sethduuid` command

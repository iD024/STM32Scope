/**
 * @file    scope_app.h
 * @brief   Application glue: binds the SCPI parser to the acquisition modules.
 */
#ifndef SCOPE_APP_H
#define SCOPE_APP_H

void scope_app_init(void);
void scope_app_poll(void);

#endif /* SCOPE_APP_H */
